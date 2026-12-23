---
name: rn-pad-perf-loop
description: Use when diagnosing, profiling, fixing, or auditing frame drops, scroll jank, idle battery/FPS drain, image oversampling, or large-screen layout breakage in React Native / Expo apps on Android tablets or iPads (60Hz/90Hz/120Hz, FlashList/FlatList, Reanimated, expo-image/Glide, resident tabs, Split View, or native bridge modules).
---

# React Native / Expo Pad & iPad 性能优化闭环

面向 **React Native / Expo（含 Reanimated、FlashList/FlatList、`expo-image`/Glide/SDWebImage 与 Android/iOS 原生桥接模块）** 的平板端（Android Pad + iPad，60/90/120Hz 高刷屏）端到端性能诊断、根因消融、真机压测与全仓静态审计闭环。

> **核心心法**：高刷中端平板（如 90Hz = 11.1ms 预算、120Hz = 8.3ms 预算）上的严重卡顿几乎从不是单一原因，而是 **「图片/解码异常风暴 + 不可见驻留层高刷空转 + 滚动期 Reanimated/React 级联重绘 + 平板大屏布局/图宽错配」** 四层共振。必须先止住隐藏空转、用栈级证据锁定所有共振层，再在干净分支一次修齐并用同口径真机数据闭环验收。

---

## 一、四条铁律（不可违背）

1. **先测 5s 静止空转，再测滑动（Idle-First Gate）**
   - 任何滑动基准前，先跑 5s 无触控 `dumpsys gfxinfo` + `uiautomator dump`。
   - 若静止 5s 仍在持续出帧（或 `uiautomator dump` 报 `could not get idle state`），说明有隐藏驻留页/弹窗/原生 View 在高刷空转——它会污染所有滑动帧数据。
   - **必做多轮回访验证**：不能只测冷启静止；必须打开并关闭所有驻留入口（如 Create、评论弹窗、相邻 Tab）返回目标页后再复测 5s 静止 = **0 帧**。
2. **栈级归因先行，拒绝凭感觉盲改**
   - 禁止只看代码猜测瓶颈。通过 `framestats` 管线分阶段拆解 + Logcat + `simpleperf`/`Perfetto`/探针（Android）或 Instruments（iOS）锁定每层耗时的真实函数栈。
   - **双工作树严格隔离**：探针/插桩构建只放在临时分支/worktree（如 `perf/<slug>-probe`）；正式修复必须在基于目标基线（如 `origin/dev`）的全新干净 worktree（`perf/<slug>`）实施，零探针代码残留。采样完立刻恢复 `security.perf_harden=1` 并清理 `/data/local/tmp/*`。
3. **同口径多基线对照 + 诚实边界**
   - 用固定脚本（相同起止坐标、时长、间隔、次数）对比：**线上零探针基线**、**Dev 基线**、**同平板健康对照页**、**修复后 Run 1（冷缓存）**、**修复后 Run 2（热缓存）**。
   - **同时报告卡顿率（Janky %）与渲染总帧数（Total frames）**：严重卡顿会吃掉 VSync 导致总帧数偏低，修复后帧吞吐翻倍（如 250 → 507 帧）与卡顿率腰斩同样关键。
   - Android 实测不能替代 iOS/iPad 运行态结论，未覆盖端必须显式标为未验证。
4. **双端原生对等 + 单一事实源**
   - 每修一处原生生命周期/渲染泄漏，立即检查另一端对等实现（Android `onVisibilityAggregated` ↔ iOS `didMoveToWindow`；Android `ViewTreeObserver.OnPreDrawListener` ↔ iOS `NotificationCenter.removeObserver` / `scrollViewDidScroll`）。
   - 禁止在列表卡片里用 `useEffect setState` 或局部影子状态覆盖权威 Store（如 FlashList 回收与防抖双击取消场景）。

---

## 二、六阶段标准闭环流程

```text
[Stage 1 基线与静止门禁] -> [Stage 2 栈级剖析] -> [Stage 3 静态全仓扫雷]
          -> [Stage 4 干净分支修复] -> [Stage 5 同口径真机回归] -> [Stage 6 终审与交付]
```

### Stage 1：基线采集与 Idle-First 门禁
1. 记录设备档位：型号、SoC、分辨率、刷新率（计算单帧预算 `1000 / Hz` ms）、OS 版本。
2. 采集线上包（零探针）与目标基线包的 **5s Idle** + **固定 10 次滑动（如 6 上 + 4 下）** `dumpsys gfxinfo <pkg> framestats`、Logcat 与视图树快照（`dumpsys activity <pkg>/<MainActivity>`）。
3. 使用内置脚本拆解各阶段耗时：
   ```bash
   python3 <skill_dir>/scripts/parse_gfxinfo_framestats.py \
     baseline_prod.txt baseline_dev.txt after_run1.txt after_run2.txt
   ```
   判读速查与采样命令见 [references/android-probe-and-gfxinfo.md](./references/android-probe-and-gfxinfo.md)。

### Stage 2：栈级归因（按管线异常定向钻取）
按 `parse_gfxinfo_framestats.py` 暴露的瓶颈阶段选择钻取工具：
- **`Total` 高 & `VsyncLag` / `Anim->Traversal` 高**：主线程/JS 线程阻塞（Reanimated ShadowNode 克隆、React 级联重渲染、FlashList 回收 `useEffect setState`、主线程 `Log.w`/IPC）→ 抓 `simpleperf`（分 `main` / `mqt_v_js` / `RenderThread` 调用图）与 `Perfetto`；
- **`SyncUpload` / `Slow bitmap uploads` 高**：大图过采样（平板按 2 列算图宽、缺 CDN `transform.width`）或解码异常风暴（错误 BlurHash scheme、无上限缓存）→ 扫 Logcat `Glide` / `Image` / `calloc`；
- **`IssueDraw (RT)` / `GPU` 高**：大屏过绘（无 Banner 仍挂全屏 `LinearGradient`/`Animated.View`、实时画面叠 `BlurView`、CPU 逐帧拼接 SVG `d` 路径）→ 查视图树 `LinearGradientView` / `SvgView` / `BlurView` 数量；
- **Idle 5s > 0 帧**：查所有隐藏驻留层（预加载 Tab、常驻浮层、未卸载骨架/Shimmer/Refresh Spinner、常驻 `onPreDraw` 监听）。

### Stage 3：一键静态全仓扫雷（找同源兄弟坑与双端对等缺口）
在修复前后均可对目标工作树运行内置扫描器，数秒定位 7 类高频 Pad/iPad 结构性隐患：
```bash
python3 <skill_dir>/scripts/rn_pad_static_audit.py <repo_root>
```
完整 6 大类反模式清单与标准改法（含 iOS/Android 双向对等项）见 [references/pad-rn-antipatterns.md](./references/pad-rn-antipatterns.md)。

### Stage 4：干净分支实现（严格隔离探针）
1. 从 `origin/dev`（或主干）新建独立 worktree，**绝不触碰主仓未提交 WIP**，也绝不从探针分支 cherry-pick 未审计代码。
2. 按影响半径分批改完并补齐防回归单测：
   - 占位协议 / 图片分桶（验证协议前缀正则与手机/平板断点）；
   - 滚动热路径（拆离无动效紧凑组件、移除回收 `useEffect setState`、稳定回调与 `header`/`footer`、按需挂载背景渐变与 Reanimated 订阅）；
   - 隐藏态停播（为骨架、`LoadingIcon`、`ScanningBorder`、倒计时 `setInterval`、下拉刷新指示器、原生 `Choreographer`/`CADisplayLink`/`OnPreDrawListener` 增加可见性门禁）；
   - 平板大屏布局与响应式尺寸（统一列数常量、封顶大卡宽度、清理模块顶层 `Dimensions.get("window")`）。
3. 对每个修改的异步/监听/动画资源做 **5 出口自查**：正常结束、切换/覆盖、取消、超时、detach/unmount 清理。

### Stage 5：同口径真机回归与功能 Smoke
1. **必须打干净的 Release / E2E-Release 包实装真机**（禁止仅靠 Debug/Metro 或单测宣布修复，真机冷启可立刻暴露 mock 掩盖的运行期 `ReferenceError` 或原生崩溃）。
2. 执行完整真机矩阵：
   - **冷启验证**：截屏确认无红屏、布局与像素无退化；
   - **Idle 门禁 × 3**：冷启目标页 5s Idle = `0` 帧 + `uiautomator dump` 成功；打开关闭驻留页（如 Create）后 5s Idle = `0` 帧；往返重型页/弹窗后 5s Idle = `0` 帧；
   - **Scroll 基准 × 2**：Run 1（冷缓存）+ Run 2（热缓存）完全同口径滑动脚本，用 `parse_gfxinfo_framestats.py` 输出阶段对比；
   - **Logcat & 视图树核证**：确认异常日志计数归零、命中预期小图桶与占位缓存、冗余全屏遮罩 View 计数下降。

### Stage 6：终审、门禁与提交交付
1. 跑全量触达范围检查：`git diff --check`、ESLint（0 error）、触达文件 `tsc --noEmit`（0 error）、关联 Jest 全过、仓内契约门禁、原生编译与单测（Gradle / Xcode）。
2. 自审 `git diff`：确认无探针库/调试日志/敏感信息；确认 `React.memo` 未破坏依赖动态 Hook/Mock 的测试；确认所有乐观状态不遮蔽权威 Store。
3. 提交信息与 PR 报告**只写实际执行的命令与真机实测数据**，明确列出未验证项（如 iOS 真机）。

---

## 三、六大 Pad RN 高频反模式速查（详版见 `references/pad-rn-antipatterns.md`）

| 类别 | 典型症状 | 高频根因 | 根治手段 |
|---|---|---|---|
| **1. 图片/占位协议与过采样** | 滚动期 `SyncUpload` 飙升、Logcat 刷 Glide/Image 异常、大块 `calloc` | 裸 BlurHash 缺 `blurhash:/`；平板 3 列仍按 `SCREEN_W / 2` 算图宽；小图缺 `transform.width`；iOS 原生 `NSCache` 无上限且主线程解码 | 强制 `blurhash:/` 协议守卫；短边 `>= 600dp` 按 3 列分桶并封顶大卡宽；所有 `SmartCachedImage` 显式传 `width`；iOS 原生设 `totalCostLimit` + 后台降采样 |
| **2. 隐藏驻留层高刷空转** | 静止 5s 出帧数百次、`uiautomator` 超时、发烫耗电 | 预加载 Tab/常驻 Overlay 的 `Animated.loop`、`withRepeat`、iOS 自定义下拉刷新 `opacity:0` 常驻 `<LoadingIcon />`、Android `Choreographer` 未听 `onVisibilityAggregated`、`setInterval` 未守卫 | 按 Panel/Page/Tab 聚焦态启停动画与计时器；iOS 列表优先 `useNativeRefresh={true}` 且折叠态停转；Android 原生响应 `onVisibilityAggregated(false)` 停帧回调 |
| **3. 滚动期 Reanimated / React 风暴** | `mqt_v_js` / `Anim->Traversal` 占大头、`libreanimated` 克隆 ShadowNode | 无视觉载体时仍写 `scrollY.value`；`useAnimatedScrollHandler` 每帧无条件 `withSpring(0)`；紧凑卡片挂多余 Reanimated Hook；FlashList 回收 `useEffect setState`；内联 `header`/`onScroll` 闭包 | 条件挂载动画载体组件；加 `if (pullDistance.value !== 0)` 守卫；拆出零 Hook 紧凑组件；从 Store 直接派生状态消除回收二次渲染；memo 化列表 props |
| **4. CPU 过绘与逐帧路径计算** | `IssueDraw (RT)` / `GPU` 高、大屏掉帧 | 全屏 `LinearGradient`/`BlurView` 叠在列表/WebView 上；`ScanningBorder` 每帧拼接 SVG `d` 字符串；原生 `onPreDraw` / `scrollViewDidScroll` 逐帧同步 `layoutIfNeeded` | 静态 `<Svg>` 改 GPU `transform: rotate`；按需挂载背景渐变；`OnPreDrawListener` 按需注册并复用 `Rect`；iOS 滚动期跳过无变化 `layoutIfNeeded` |
| **5. 平板列数错配与大卡超屏** | 卡片压扁变糊、单卡比屏幕还高、右侧大片黑边 | 网格硬编码 2 列但高度/图宽已走 3 列；横向卡片按 `SCREEN_W * 0.6` 未封顶；聊天气泡按比例拉伸至 700–900pt | 列数/高度/图宽共用单一常量 `FEED_COLUMN_COUNT`；平板大卡与聊天气泡设置 `maxWidth` 上限；多 Tab 行容器只渲染活跃与相邻目标 Tab |
| **6. 分屏 / 横屏 / 静态视口固化** | 旋转或 Split View 后隐藏弹窗漏出底边、Pager 错位、键盘遮挡错位 | 模块顶层固化 `Dimensions.get("window")`；iOS 视口高度取 `Math.max(w, h)`；iOS 键盘遮挡未做 `window.convert`；`removeObserver(array)` 传入数组导致泄漏 | 统一改 `useWindowDimensions()`；iPad 取消竖屏锁高；键盘 frame 经 `window.convert(..., from: nil)` 换算；逐个 `forEach` 注销 observer 并补 `deinit` |

---

## 四、工具与参考文档

- **Framestats 多文件对比脚本**：`scripts/parse_gfxinfo_framestats.py`（支持 Android 12–16 CSV 表头，自动输出摘要表与 10 段管线 p50/p90/p95/max）
- **RN Pad 静态隐患扫描器**：`scripts/rn_pad_static_audit.py`（扫描 7 类跨端/原生 Pad 反模式并按文件行号汇总）
- **反模式与双端代码模板**：[references/pad-rn-antipatterns.md](./references/pad-rn-antipatterns.md)
- **Android 深度剖析与真机采样 SOP**：[references/android-probe-and-gfxinfo.md](./references/android-probe-and-gfxinfo.md)
