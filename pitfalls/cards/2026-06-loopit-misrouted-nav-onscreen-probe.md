# 屏幕浮层导航探针的三个坑（iOS Alert 截断 / release 栈乱码 / `| tail` 缓冲）

## Symptom

给"莫名跳转"bug 加 expo-router 导航探针、并打 release 包给非开发用户复现时，踩到三个相互独立的坑：

1. 用原生 `Alert.alert(title, 长堆栈)` 显示调用栈，iOS 上栈被**截断**，截图看不全。
2. release 包里探针弹窗能弹，但堆栈是 `index.android.bundle:1:234567` 这种**无函数名乱码**，无法定位。
3. 后台跑 `./gradlew assembleProdRelease 2>&1 | tail -40` 看打包进度，输出**一直停在启动行**，看不到实时进度，误以为卡死。

## Context

- 项目：Loopit (`leap_loopit_rn`)，RN 0.81.5 + expo-router，Gradle 8.14.3。
- 场景：feed 内 H5 游戏点击莫名跳「通知页/搜索页」，复现者是非开发用户（无开发者模式、不懂 adb logcat），需屏幕可视化抓导航来源。
- 日期：2026-06。

## Root Cause

1. **iOS `UIAlertController` 的 message 不可滚动、长文本截断**；Android 的 AlertDialog 可滚动，所以只在 iOS 暴露。
2. **release 构建的 JS bundle 默认 minify**（Metro 压缩），函数名/文件名被抹成 bundle 偏移；`new Error().stack` 拿到的是压缩后位置。Metro(dev) 不压缩所以可读。
3. **管道 `cmd | tail` 会缓冲**：`tail` 要等 stdin(gradle) 结束才输出最后 N 行，所以长进程中途看不到任何东西——不是卡死，是缓冲特性。

## Fix

1. 弃用 `Alert.alert`，改自定义 RN `<Modal transparent>` + `<ScrollView>` + `<Text selectable onLongPress={copy}>` + "复制堆栈"按钮（`expo-clipboard` `Clipboard.setStringAsync`）。弹窗显示前 8 帧防截断，`console.log` 打全量 18-24 帧。
2. **可读栈一律走开发者自己的 Metro 复现**（栈带文件名:行号）；release 包只用于"让用户复现确认现象 + 截图"。兜底：release 构建会生成 sourcemap（`android/app/build/intermediates/sourcemaps/react/prodRelease`），必要时用它反解乱码栈。
3. 判断 gradle 实时进度别看 `| tail` 的输出文件，改看**进程 + 构建目录 mtime**：
   ```bash
   pgrep -fl GradleDaemon                                   # daemon 在不在
   find android/app/build -type f -mmin -2 | tail            # 近 2 分钟有无产物刷新
   find android/app/build/intermediates -type d -mmin -3     # 当前在跑哪个 task
   ```

## Verification

- iOS/Android 浮层都能完整显示+复制堆栈，长栈不截断。
- Metro 复现的栈含 `at onPress (Xxx.tsx:NN)` 可读帧。
- `assembleProdRelease` 实际产物：`android/app/build/outputs/apk/prod/release/app-prod-release.apk`（~157M，15-16 分钟，BUILD SUCCESSFUL）。

## Prevention

- 下次做"屏幕可视化诊断浮层"，默认上 Modal+ScrollView+复制，**不用 Alert 显示多行**。
- 探针**不 gate `__DEV__`**（release 要弹），但诊断完必须删（探针文件 + `_layout.tsx` import/挂载）。
- 涉及非开发用户复现，提前说清"release 栈不可读、真正定位靠 Metro"，别指望用户的乱码栈。
- 任何后台长命令想看实时进度：别 `| tail`，直接 tail 输出文件或用进程/mtime 判断活跃度。
- 关联 playbook：`playbooks/diagnose-misrouted-navigation.md`。

## Keywords

expo-router, router.push, 莫名跳转, 误触发导航, navigation probe, 屏幕浮层, Alert 截断, iOS UIAlertController truncate, release minify stack, sourcemap, bundle offset, gradle | tail 缓冲, assembleProdRelease, new Error().stack, expo-clipboard, Loopit, native-feed, 免 adb 调试
