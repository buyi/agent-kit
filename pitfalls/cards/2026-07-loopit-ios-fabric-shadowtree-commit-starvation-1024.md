# iOS Fabric ShadowTree commit 饿死（attempts < 1024）：真机大 commit 必中（120Hz 最易、60Hz 也中），Debug=SIGABRT、Release=livelock，修复 = RN `preventShadowTreeCommitExhaustion`（Info.plist 一个键）

> 2026-07-07,Loopit Topic L2(hashtag 详情页)。一次教科书级"嫌疑人链"排查:header 动画 → remount 假象 → 应用层错峰门 → Reanimated 菊花 → 最终收口到 RN Fabric 官方已知 starvation bug。全程 instrumentation 实锤,零猜测收敛。07-08 在 60Hz iPhone 13 + 另一分支再次命中(见「再次命中」节)。

## Symptom

两种构建形态,同一根因:

- **Debug:SIGABRT 闪退。** Topic L2(`TopicDetailScreen`,collapsible header + sticky tab + 横滑双 tab + FlashList v2 双列 masonry)深滚触发 loadMore,20 条 append 上屏瞬间崩;或任何"重页面大 commit"入口(如设置页 push `/dev-tools`)秒退。
- **Release:livelock 假死。** 断言被编译掉,`while(true)` 无限重试——页面冻结 + JS 线程烧 CPU(50-70% 持续数分钟),设备上留下 `Loopit.cpu_resource-*.ips` 报告(热栈 offset 与崩溃栈同源:completeSurface/ShadowTreeRegistry::visit)。**cpu_resource 报告是这个病在 Release 下的前兆/侧写。**
- 设备范围:**不限 120Hz ProMotion,60Hz iPhone 13 实锤也中**(120Hz 只是窗口更窄更易中);iOS 模拟器不复现;Android 未复现。
- 崩溃报告(.ips)签名——这个病的**身份证**:

  ```
  Thread: com.facebook.react.runtime.JavaScript
    __assert_rtn
    facebook::react::ShadowTree::commit(...)        ← attempts < 1024 断言
    facebook::react::UIManager::completeSurface(...) ← React render 的整树提交
    ... RuntimeScheduler_Modern::runEventLoop
  ```

- Metro 侧特征:`loadMore promise settled` 之后**一片死寂**——append 后的 render 日志、effect 日志、`setInterval` 心跳全部缺席。JS 线程死在 commit 重试循环里(1024 次重试期间 JS 完全阻塞),然后 abort。

## Context

- RN 0.81.5 / Expo SDK 54 / Reanimated ~4.1.1(实装 4.1.6)/ FlashList ^2.2.0(masonry 双列)/ newArchEnabled=true(bridgeless)。
- iOS 原生工程 checked-in(`ios/leaprn/`),AppDelegate 走 `ExpoAppDelegate` + `ExpoReactNativeFactory`。
- 页面:两个 `useFeedFlowState`(hot/latest)+ 共享浮层 header(anchorProgress 三态 VM)+ `GridDetailView`(CustomRefreshFlashListView)。

## Root Cause

Fabric `ShadowTree::commit` 是**乐观锁 + 无限重试**:transaction(整树 clone + Yoga layout)在锁外执行,期间任何其它线程成功 commit 都会使本次尝试作废重来;连败 1024 次触发 `react_native_assert(attempts < 1024)` abort。RN 官方定性为 **Starvation**([RN #51870](https://github.com/facebook/react-native/issues/51870),姊妹票 [Reanimated #4660](https://github.com/software-mansion/react-native-reanimated/issues/4660))。

本案两个提交方:

- **每帧小 commit(UI/main 线程,关不掉)**:
  - iOS native ScrollView 滚动的每一帧都向 ShadowTree 提交 contentOffset state 更新——**没有任何让路机制**,是滚动场景的主凶;
  - Reanimated 4.1.x iOS 无非布局属性快速通道(`IOS_SYNCHRONOUSLY_UPDATE_UI_PROPS` 4.2.0 才有),常驻旋转菊花(LoadingIcon)也是每帧一 commit——静止场景的竞争方(不过 Reanimated 4 默认有 commit pausing 给 React 让路,危害小于 ScrollView)。
- **大 commit(JS 线程)**:loadMore 20→40 条 masonry 的 `completeSurface`,debug(-O0 pods)下单次 layout 远超一帧。

算术:120Hz 真机窗口 8.3ms,大 commit 挤不进两次小 commit 之间 → 每次重试都被 invalidate → 1024 连败 → abort;60Hz 真机窗口 16.6ms,大 commit 够大(重页面/低端机)照样挤不进。模拟器靠 Mac CPU 快把单次尝试压进窗口 → 永不复现。**"模拟器不崩、真机崩"不是玄学,是帧率×单次 commit 耗时的算术。**

Debug/Release 分叉:`react_native_assert` 只在 Debug 生效 → Debug 表现为 1024 次断言 SIGABRT;Release 断言编译掉,同一循环变成无限重试 livelock(冻结 + 烧 CPU)——**Release 不是没病,是病得更隐蔽**,因此修复不做 Debug/Release 分流。

## 排查弯路(嫌疑人链,每一步都有实锤依据,可复用)

1. **header `top` 布局动画**(每帧 Fabric commit 的直觉嫌疑)→ DEV worklet 计数器实测:滚动时 anchorProgress mapper 55 次/s,但下游 style 0 次/s——三态 VM 端点返回**字面量常量 0/1** + Reanimated `valueSetter` **等值去重**(`valueSetter.ts:82`,同值写入不通知 listener)= sticky 态零传播。**无罪。**
2. **崩溃前出现 GridDetailView 新实例**(viewInstanceId 3/4,像整屏 remount)→ 加 mount/unmount 探针后下一轮复现:零 remount 事件。**干扰项**(是复现操作间隙的正常导航残留)。
3. **应用层"滚动错峰门"**(fetcher 返回前等 scrollY 静止)→ 失败,而且是**结构性失败**:①猛滑间隙 130ms 微停顿就放行;②门挡的是"数据交还"时刻,真正脆弱的是其后 100~300ms 的 render+commit 窗口,时机天生错位。**应用层错峰堵不死 RN 内部竞态,别再试。**
4. **footer LoadingIcon**(Reanimated `withRepeat` 无限旋转,只在 loadingMore 渲染,窗口完全重合)→ 换原生 `ActivityIndicator` 后仍崩。不是唯一凶手,但它确实每帧 commit,替换保留。
5. **"触发 loadMore 后停手不滚"也崩** → 一度推翻"滚动中"前提;实际是当时菊花还在转(静止场景的竞争方)。
6. Web 检索崩溃签名 → RN 官方 issue 收口,官方 flag 一次性根治所有竞争方组合。

## Fix

**一个键:`ios/leaprn/Info.plist` 加 `ReactNativeReleaseLevel = experimental`。**

生效链路:`ExpoReactNativeFactory`(expo/ios/AppDelegates/ExpoReactNativeFactory.swift)启动时读该 Info.plist 键 → `RCTReactNativeFactory initWithDelegate:releaseLevel:` → 装 `ReactNativeFeatureFlagsOverridesOSSExperimental` 预设 → **`preventShadowTreeCommitExhaustion = true`**。开启后行为:**3 次乐观重试失败即转互斥锁提交**(替代无限重试),Debug/Release 行为一致。

- **净增量评估(重要,别被 experimental 吓住)**:继承链 Experimental : Canary : Stable(RN 0.81.5)。本项目(bridgeless,新架构五件套 Stable 基类已全开)下对 stable 的**有效差量仅 `preventShadowTreeCommitExhaustion` 一个**——Canary 新增的 `useTurboModuleInterop` 在 iOS 无消费方(bridgeless 下 `RCTRootViewFactory` 无条件强开 ObjC 层 interop),Experimental 另两个 flag 为 Android-only。
- **升级义务**:RN 升级时必须重新 diff `featureflags/ReactNativeFeatureFlagsOverridesOSS*.h` 三个头文件,确认差量集合未漂移(experimental 预设内容随 RN 版本变)。
- 只开 iOS(Android 未复现不陪跑;expo-build-properties 0.12.5 尚不支持 `reactNativeReleaseLevel` 配置项,直接写 plist);Android 若要开:`android/gradle.properties` 加 `reactNativeReleaseLevel=experimental`(链路:gradle property → BuildConfig.REACT_NATIVE_RELEASE_LEVEL → MainApplication 设 `DefaultNewArchitectureEntryPoint.releaseLevel`,Expo 模板已接好),Android 净增量多两个 Android-only 性能 flag。
- **重 build app 即可**:键是运行期读取,无需 pod install;Metro reload 无效(plist 在 app bundle 里)。Debug/Release 全构建生效。
- RN 0.85 会有 commit 机制正式 revamp,转正后评估移除此键。
- 相关但没用上:Reanimated `DISABLE_COMMIT_PAUSING_MECHANISM`(治 sticky header 抖动,且**必须** RN flag 先开才安全);`IOS_SYNCHRONOUSLY_UPDATE_UI_PROPS` 需 Reanimated ≥4.2.0。

顺手修掉的两个真 bug:
- probe 快照 getter(每 render 新函数)被塞进 effect deps,把"切 tab 才跑"的 offset-restore effect 变成"每 render 都跑",loadMore 中途把惯性滚动中的列表 `scrollToOffset` 硬拽回旧位置 → getter 走 ref,deps 收回 `[sort]` 语义。
- footer 菊花 LoadingIcon → 原生 `ActivityIndicator`(Reanimated 旋转在 iOS 4.1.x = 每帧 ShadowTree commit,"大 commit 同窗"的位置禁用)。

## Verification

- flag 生效标志:启动 NSLog `_setUpFeatureFlags called with release level 1`(1=Experimental,0=Canary,2=Stable)。
- 原两种必崩姿势全部通过:①持续猛滑触发 loadMore;②触发后停手等 append 上屏。均不再崩,20 条正常追加。
- 现场归档:`~/yongyue/loopit-verify-runs/2026-07-07-ios-device/`(syslog + .ips)。

## 再次命中(2026-07-08, tab3 分支)

- 现象变体:**60Hz iPhone 13 也中**(不限 120Hz);触发姿势=设置页点版本号 push `/dev-tools`(重页面大 commit),秒退桌面;此前 `Loopit.cpu_resource-*.ips`(50-70% CPU 数分钟)是**前兆**——JS 线程在 commit 重试循环里空转,热栈 offset 与崩溃栈同源(completeSurface/ShadowTreeRegistry::visit)。
- 根因补充:修复 commit 3a8b494a2 只在 `feature/hashtag-usercase`;**任何在它之前切出的分支(如 claude/tab3-restructure-native-deuejc)都缺 Info.plist flag,同病必复发**。已手工把 Info.plist 7 行搬到 tab3 分支;merge 时注意去重。

## Prevention

- **崩溃签名速判**:.ips 栈 `ShadowTree::commit ← completeSurface` + SIGABRT + "模拟器不崩真机崩/大 commit 场景(列表 append、重页面 push)崩" = 这个病,直接上 flag,不要从业务代码找起。**Release 侧写**:`*.cpu_resource-*.ips`(JS 线程高 CPU 数分钟,热栈 completeSurface/ShadowTreeRegistry::visit)= 同病的 livelock 形态。
- **修复类 flag 是"分支携带物"**:修复 commit 只存在于打它的分支;任何在其之前切出/并行的分支同病必复发(07-08 tab3 分支实锤)。同签名复发第一步:`grep ReactNativeReleaseLevel ios/leaprn/Info.plist` 查该分支有没有 flag;长期靠尽快 merge 回主干消灭。
- **iOS 真机日志三件套认知**:JS console 只到 Metro(不进 syslog);C++ 断言文本走 stderr(idevicesyslog 抓不到);崩溃真相在 `.ips`(`idevicecrashreport -k -e <dir>` 拉取);**iOS 对同签名崩溃报告日内限流**——复现 N 次往往只有第一份报告,别等新的。
- **worklet 内计数器禁用 SharedValue**:会被 useAnimatedStyle 捕获成依赖,自增触发 style 自跑死循环;用 UI runtime 裸 `global` 对象 + `runOnUI` 每秒快照轮询回 JS。
- **三态 VM 端点冻结契约**:collapse/anchor 类 driver 在端点必须返回**字面量常量**(0/1),靠 Reanimated valueSetter 等值去重实现零传播;改成 interpolate 连续式写法,浮点尾差会悄悄破功且无报错。
- 常驻 Reanimated 旋转动画(菊花/雷达/呼吸灯)在 iOS Reanimated <4.2 上每帧走 ShadowTree commit——凡与"大 commit 窗口"(loadMore/refresh/整页替换)共存的位置,用原生 ActivityIndicator 或升 4.2+ 开同步通道。
- 每 render 变化的函数(probe/日志 getter)进 effect deps = 悄悄改变 effect 触发语义,review 时对"deps 里有 useCallback 产物"多问一句它的重建频率。

## Keywords

attempts < 1024, ShadowTree commit, Fabric starvation, completeSurface, SIGABRT, react_native_assert, preventShadowTreeCommitExhaustion, ReactNativeReleaseLevel, experimental, OSSExperimental, ProMotion 120Hz, 60Hz iPhone 13, 模拟器不崩真机崩, FlashList masonry loadMore, Release livelock, cpu_resource ips, 页面冻结烧 CPU, Reanimated valueSetter 等值去重, IOS_SYNCHRONOUSLY_UPDATE_UI_PROPS, commit pausing, idevicecrashreport, ips 限流, worklet 计数器 sharedValue 死循环, 分支缺 flag 复发, ReactNativeFeatureFlagsOverridesOSS 头文件 diff, RN 51870

## Links

- [RN #51870 [Starvation] Assertion failed: (attempts < 1024)](https://github.com/facebook/react-native/issues/51870)
- [Reanimated #4660 Crash on react_native_assert(attempts < 1024)](https://github.com/software-mansion/react-native-reanimated/issues/4660)
- [Reanimated feature flags 文档](https://docs.swmansion.com/react-native-reanimated/docs/guides/feature-flags/)
- [Reanimated performance 指南(sticky header jittering 配方)](https://docs.swmansion.com/react-native-reanimated/docs/guides/performance/)
- [Discussion #8950(为什么要 releaseLevel experimental)](https://github.com/software-mansion/react-native-reanimated/discussions/8950)
