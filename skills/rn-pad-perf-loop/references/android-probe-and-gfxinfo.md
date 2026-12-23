# Android 平板深度剖析与真机采样 SOP（含 iOS 对等指引）

## 1. 标准采集前置检查

```bash
SERIAL=<device_serial>
PKG=<package_name>   # 例：线上 com.seedleap.loopitapp / 测试 com.seedleap.loopitapp.test

# 1) 查设备规格与刷新率（计算帧预算 = 1000 / Hz）
adb -s "$SERIAL" shell "getprop ro.product.model; getprop ro.soc.model; wm size; wm density; dumpsys display | grep -m1 'mRefreshRate\|renderFrameRate'"

# 2) 亮屏解屏（避免息屏导致 0 帧误判）
adb -s "$SERIAL" shell input keyevent KEYCODE_WAKEUP
adb -s "$SERIAL" shell wm dismiss-keyguard
```

---

## 2. Idle-First 5 秒门禁（必在滑动之前执行）

```bash
adb -s "$SERIAL" shell dumpsys gfxinfo "$PKG" reset > /dev/null
sleep 5
adb -s "$SERIAL" shell dumpsys gfxinfo "$PKG" framestats > idle_5s.txt
adb -s "$SERIAL" shell uiautomator dump /sdcard/idle_check.xml
```

**判读标准**：
- **健康**：`Total frames rendered: 0`（或极少数系统状态栏刷新 ≤ 2 帧）且 `uiautomator dump` 成功。
- **异常**：5s 出帧数十至数百帧（如 90Hz 满跑 ≈ 450–485 帧）或 `uiautomator dump` 报 `ERROR: could not get idle state` → 必然存在隐藏层/常驻动画/Choreographer 泄漏！
- **多入口回访必测**：冷启进目标页测一次 → 打开关闭常驻创作页/浮层后测一次 → 切换相邻重型页/弹窗返回目标页后再测一次。

---

## 3. 同口径 10 次滑动基准脚本（冷滑 + 热滑）

坐标按目标平板分辨率固定（示例为 1200×1920 竖屏）：

```bash
run_scroll_bench() {
  local tag="$1"
  adb -s "$SERIAL" logcat -c
  adb -s "$SERIAL" shell dumpsys gfxinfo "$PKG" reset > /dev/null
  for i in 1 2 3 4 5 6; do
    adb -s "$SERIAL" shell input swipe 600 1550 600 450 280
    sleep 0.25
  done
  for i in 1 2 3 4; do
    adb -s "$SERIAL" shell input swipe 600 500 600 1550 280
    sleep 0.25
  done
  sleep 0.5
  adb -s "$SERIAL" shell dumpsys gfxinfo "$PKG" framestats > "scroll_${tag}.txt"
  adb -s "$SERIAL" logcat -d > "scroll_${tag}_logcat.txt"
  adb -s "$SERIAL" exec-out screencap -p > "scroll_${tag}.png"
}

run_scroll_bench run1_cold
run_scroll_bench run2_warm
```

**Logcat 必扫异常关键字**：
```bash
grep -cE 'Expected URL scheme|Load failed for|GlideExecutor|ReactNativeJS.*(Error|Exception)' scroll_run1_logcat.txt
# 核对实际命中的 CDN 宽度与 decoded 尺寸、Blurhash 缓存命中：
grep -E 'Finished loading BitmapDrawable' scroll_run1_logcat.txt | head -n 30
```

**视图树过绘检查**：
```bash
adb -s "$SERIAL" shell dumpsys activity "$PKG/.MainActivity" > activity_views.txt
grep -c 'LinearGradientView' activity_views.txt
grep -c 'SkeletonShimmerView' activity_views.txt
grep -c 'RichTextInputView' activity_views.txt
```

---

## 4. `framestats` 管线各阶段归因指南

运行 `python3 <skill_dir>/scripts/parse_gfxinfo_framestats.py` 后，按热点阶段定位责任层：

| 阶段 | 计算公式 | 偏高时的典型根因 |
|---|---|---|
| **`VsyncLag`** | `Vsync - IntendedVsync` | 主线程被上一帧或同步阻塞工作（主线程打日志、Binder IPC、GC）拖住，错过当前 VSync |
| **`Anim->Traversal`** | `PerformTraversalsStart - AnimationStart` | `Choreographer` 动画回调过重：RN Fabric `SurfaceMountingManager` 挂载/回收、`libreanimated` ShadowTree 更新、`Animated.loop` |
| **`Traversal->Draw`** | `DrawStart - PerformTraversalsStart` | Measure/Layout 树过深、无效 `requestLayout`、常驻 `OnPreDrawListener` 全树计算 |
| **`Draw->SyncQueued`** | `SyncQueued - DrawStart` | DisplayList 录制过重：大量 `SvgView` 路径重建、大屏复杂裁切/阴影 |
| **`SyncUpload`** | `IssueDrawCommandsStart - SyncStart` | 位图上传慢：平板 3 列拉了 720/1440px 大图、解码风暴、频繁新建纹理 |
| **`IssueDraw (RT)`** | `SwapBuffers - IssueDrawCommandsStart` | RenderThread 提交慢：全屏多层 `LinearGradient` / `BlurView` 过绘、大分辨率离屏缓存 |
| **`GPU`** | `GpuCompleted - SwapBuffers` | 像素填充率受限（如 Adreno 619 推 1200×1920 @ 90Hz 叠多层半透明全屏覆盖） |

---

## 5. Android `simpleperf` & 探针安全规范

当 `framestats` 确认存在热点但无法直接锁定函数时，在独立探针分支/调试包上使用 `simpleperf` 或本地探针库（如 `libhookprobe.so`）：

1. **开启与恢复 `perf_harden`（强制收尾）**：
   ```bash
   adb -s "$SERIAL" shell setprop security.perf_harden 0
   # 采样 5s（分 idle 与 scroll 两次，使用 --call-graph dwarf 或 fp）
   # 采样结束后必须立即恢复：
   adb -s "$SERIAL" shell setprop security.perf_harden 1
   adb -s "$SERIAL" shell rm -f /data/local/tmp/sp_*.data /data/local/tmp/sp_*.txt
   ```
2. **按线程拆火焰图**：重点单独导出 `main`（主线程）、`mqt_v_js`（Hermes JS 线程）、`RenderThread` 三个线程的占比与调用栈——切勿只看全进程汇总，否则 JS 线程里的 `libreanimated.so` 克隆热点会被掩盖。
3. **探针干扰识别**：如果探针自带定时热采样（如每 300s 自动停止的 sampler），须在采样器停稳后再采集 `gfxinfo` 基线，并始终保留一个**零探针线上包基线**做双重交叉验证。
4. **严格零残留**：任何 `.so`、探针加载代码、诊断日志绝不可进入正式修复分支。

---

## 6. iOS / iPad 对等验证指引

- **Instruments 必选模板**：
  - `Core Animation` + `Time Profiler`（抓 5s 静止核对 0 FPS / CPU < 1%，再抓连续滚动核对主线程 + `com.facebook.react.JavaScript` + CoreAnimation Render Server）；
  - `Allocations` + `VM Tracker`（核对 `CG raster data` / `ImageIO` 峰值内存，暴露未限流 `NSCache` 与 1440px 大图解码）；
  - `Leaks`（开关 Create / Chat 3 次，验证 `RichTextInputView` 键盘观察者与 `CADisplayLink` 零泄漏）。
- **iPad 必测形态矩阵**：竖屏、横屏、1/3 Slide Over、1/2 Split View、横竖屏切换时隐藏弹窗是否漏底边、悬浮键盘遮挡是否准确。
- 若本轮环境无真机 iPad，所有 iOS 结论仅能标注为「静态代码审计 / 单测通过」，**不得宣称 iPad 真机运行态已验证**。
