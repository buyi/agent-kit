# Pad / iPad React Native 反模式与标准修复手册

本参考汇总 React Native / Expo 应用在 Android Pad 与 iPad 高刷大屏上的 6 大结构性反模式，每项均附 **识别特征、根因机制、标准改法与双端对等检查点**。

---

## 1. 图片与占位协议 / 平板过采样

### 1.1 裸 BlurHash 缺失 `blurhash:/` scheme（`expo-image` / Glide）
- **特征**：向 `expo-image` / `SmartCachedImage` 传入 `placeholder={{ blurhash: "L56*+?..." }}` 或默认字符串 `"L56*+?..."`，但未带 `"blurhash:/"` 前缀（`expo-image` `resolveSources` 依赖协议头路由到 `BlurhashModel`，缺头时 Android Glide 走网络 URL 解析）。
- **后果**：每复用一张列表卡片即触发 `IllegalArgumentException: Expected URL scheme 'http' or 'https'`、新建解码线程、跨进程 `IPackageManager` IPC 与主线程 `Log.w("Glide", "Load failed...")`。
- **修复**：统一使用 `"blurhash:/L56*+?..."` 并在单测加 `/^blurhash:\//` 守卫。真机 Logcat 应看到 `Finished loading BitmapDrawable from MEMORY_CACHE for BlurhashModel(..., 16x16) in <1ms`。

### 1.2 平板多列封面仍按手机 2 列计算 CDN 图宽
- **特征**：全局 `FEED_COVER_WIDTH = Math.round(SCREEN_W / 2)` 未判断平板断点（短边 `>= 600dp`）。
- **后果**：800dp 平板 3 列单卡实际宽约 251dp（376px），却按 400dp 命中 `width=720` 桶，单张解码分配 ~3.1MB（相对 `width=540` / `376×564` 约 0.85MB 多消耗 3.6× 内存与纹理上传带宽）。
- **修复**：
  ```ts
  const TABLET_SHORT_SIDE_DP = 600;
  const FEED_COVER_COLUMNS =
    Math.min(width, height) >= TABLET_SHORT_SIDE_DP ? 3 : 2;
  export const FEED_COVER_WIDTH = Math.round(width / FEED_COVER_COLUMNS);
  ```
- **警惕关联错配**：把 `FEED_COVER_WIDTH` 切 3 列后，必须核对所有消费它的页面（如 Profile、Discover L2 GridDetail）是否也切成了 3 列！若页面仍硬编码 2 列，会导致卡片既宽又扁且封面放大 1.5 倍变糊。

### 1.3 比例放大无上限 & 缺 `transform.width` 的小图
- **特征**：`Math.round(SCREEN_W * 0.6)`、`SCREEN_W - 32` 用于竖图 Hero/卡片（1024pt iPad 上膨胀到 `614×921pt` 或 `992×1488pt`，超出一整屏并命中 `1440px` 桶）；或 24–48dp 小图标/缩略图调用图片组件时漏传 `transform={{ width }}` 导致下载完整原图。
- **修复**：所有按屏宽比例派生的卡片必须设 `Math.min(maxCardDp, ...)` 上限；所有小图槽位强制传逻辑 `width`（建议用脚本/lint 门禁守卫）。

### 1.4 iOS 原生图片缓存无上限 + 主线程解码
- **特征**：原生模块使用裸 `NSCache<NSURL, UIImage>()`（未设 `totalCostLimit` / 未传 `cost`）+ `UIImage(data:)` 直接赋给 `UIImageView`。
- **修复**：配置 `totalCostLimit`（如 64MB）按 `cgImage.bytesPerRow * cgImage.height` 记账，后台线程通过 `CGImageSourceCreateThumbnailAtIndex` 降采样或 `preparingForDisplay()` 预解码。

---

## 2. 隐藏驻留层高刷空转（90Hz / 120Hz Idle Drain）

### 2.1 常驻预加载 Tab / Overlay 中的骨架与呼吸动画
- **特征**：应用为了秒开，将某些 Tab（如 Drafts、Create、相邻 Explore Tab）或 Modal（如 CommentOverlay）设置为 `keepMounted` / `opacity: 0` / `translateY: screenHeight`。内部骨架（`Animated.loop`）、加载图标（Reanimated `withRepeat`）、倒计时（`setInterval`）未感知容器隐藏。
- **修复**：
  - 所有循环动画组件必须支持 `active`（或从 Context 读 `panelActive && pageActive`），`!active` 时立即 `anim.stop()` / `cancelAnimation(sv)` 并重置静态值；
  - 若平板分支压根不用 `opacity`（例如平板退化为 `<LoadingIcon />`），不要在 `useEffect` 里空跑 `Animated.loop`；
  - `LoadingIcon` 暴露 `animated?: boolean`（默认 `true`），隐藏时传 `animated={false}`。

### 2.2 iOS 自定义下拉刷新头永久空转 + 每滚动帧 `withSpring(0)`
- **特征**：自定义 `CustomRefreshFlashListView` / `CustomRefreshListView` 在 iOS 上把 `<LoadingIcon />` 永久挂载在 `opacity: 0, height: 0` 的 header 中；且 `useAnimatedScrollHandler` 写：
  ```ts
  // ❌ BAD: 每次正常上下滚动的每一帧都会新建一个 spring 动画
  } else if (offsetY >= 0 && !isRefreshing.value) {
    pullDistance.value = withSpring(0);
  }
  ```
- **修复**：
  - 加守卫：`if (pullDistance.value !== 0) { pullDistance.value = withSpring(0); }`；
  - 折叠且未刷新时停转或不挂载 `<LoadingIcon />`；
  - 优先对列表开启原生刷新（`useNativeRefresh={true}`），避免 `Animated.createAnimatedComponent(FlashList)` 带来的快滑白屏。

### 2.3 Android 原生 `Choreographer.FrameCallback` 未监听祖先不可见
- **特征**：自定义 Shimmer / 动效 View 在 `onAttachedToWindow` 启动 `Choreographer.postFrameCallback`，仅在 `onDetachedFromWindow` 停止；当父 Tab 容器变为 `GONE`/`INVISIBLE` 时，View 仍 attached，90Hz 帧回调永远不停。
- **修复**：覆写 `onVisibilityAggregated(isVisible: Boolean)`，分离「逻辑意图 `animRunning`」与「物理注册 `choreographerPosted`」：
  - `isVisible == false` → 仅移除 `Choreographer` 回调，保留 `animRunning`；
  - `isVisible == true` → 若 `animRunning`（或 `pendingStart`），自动续播；
  - `onDetachedFromWindow` / `stopAnim` → 两者同时清零。

### 2.4 iOS 原生 `CABasicAnimation` / `CADisplayLink` 离屏泄漏
- **特征**：`anim.repeatCount = .infinity` + `isRemovedOnCompletion = false` 的 spinner View 未在 `didMoveToWindow()` 判断 `window == nil` 移除动画。
- **修复**：`didMoveToWindow()` 中 `window == nil` 时移除 layer 动画（或 invalidate `CADisplayLink`），`window != nil` 时按状态恢复，并确保 `deinit` 兜底清理。

---

## 3. 滚动期 Reanimated / React 重绘风暴

### 3.1 无载体时仍驱动 `SharedValue` 与挂载全屏渐变
- **特征**：顶部 Banner 关闭的页面仍保留 `useAnimatedStyle(() => ({ opacity: ... scrollY.value }))` + 全屏 `LinearGradient`，且每次 `onScroll` 无条件写 `scrollY.value = offsetY`。
- **后果**：`mqt_v_js` / UI 线程反复经 `libreanimated.so` 克隆 `YogaLayoutableShadowNode`，且 Adreno/低端 GPU 每帧多画一整屏全分辨率半透明渐变。
- **修复**：把 `useAnimatedStyle` 与 `LinearGradient` 封装进独立的 `React.memo(Backdrop)` 子组件，仅在 `shouldShowBanner` 为真时挂载；无 Banner 且滚过依赖区域后停止高频写入 `scrollY.value`。

### 3.2 紧凑卡片的冗余动画 Hook
- **特征**：同一 Badge 组件兼容完整态（带头像轮播 Reanimated 动画 + 无障碍监听）和三列紧凑态（纯图标 + 文本），但 Hook 写在早退 `if (isCompact) return ...` 之前。
- **后果**：3 列列表每屏 9–12 张卡，每张都白建 Reanimated `SharedValue` + `useAnimatedStyle` + `AccessibilityInfo` 订阅。
- **修复**：顶层按 `variant` 分流，拆出零 Reanimated Hook 的 `CompactBadge` 子组件。

### 3.3 FlashList 回收期 `useEffect setState` 二次渲染与影子状态
- **特征**：卡片用 `useState` 缓存 `item.isLiked` / `item.likeCount`，再靠 `useEffect(() => { setIsLiked(...) }, [item])` 在单元格复用时同步。
- **后果**：每次 FlashList 回收都会「先渲染旧 item 状态 → commit → `useEffect` 触发第二次 render 才显示新 item」。
- **修复**：直接以权威 Store 为第一事实源派生（`storeVal ?? activeOptimisticForFeedId ?? itemVal`），零 `useEffect setState`；同时确保防抖双击取消（`flush` 提前返回不触发 `onSuccess`）时局部乐观态绝不遮蔽后续跨页 Store 更新。

### 3.4 `onViewableItemsChanged` 与列表 props 引用抖动
- **特征**：无角标动效的紧凑列表仍挂 `onViewableItemsChanged` 每次 `new Set(...)` 触发整页 re-render；或每次 render 新建内联 `listHeaderComponent`、`onScroll`、`contentContainerStyle`、`renderItem`。
- **修复**：不需要可见集合动效的模式直接传 `onViewableItemsChanged={undefined}`；需要时先比较集合内容相等再决定是否 `setState`；所有列表回调与样式/Header 稳定引用。
- **单测注意**：不要盲目给依赖外部可变变量（如测试里直接改 mock `windowWidth`）的叶子展示组件强包 `React.memo`，优先 memo 化卡片容器与稳定子图标。

---

## 4. CPU 过绘、逐帧 SVG 重算与 `OnPreDrawListener`

### 4.1 逐帧拼接 SVG `d` 路径（`ScanningBorder` 类）
- **特征**：在 `useAnimatedProps` 里每帧算三角函数并拼接 `M... L... A... Z` 更新 `<AnimatedPath d={...} />`。
- **后果**：60–120Hz 触发 CPU 路径解析与软件光栅化，若同时位于预加载隐藏 Tab（如 Drafts）会持续烧干 CPU。
- **修复**：若多段扇形相对夹角固定，改用一次绘制的静态 `<Svg>` 包在 `Animated.View` 内，只动画化 GPU 合成属性 `transform: [{ rotate }]`，并在 `useEffect` 清理中 `cancelAnimation` + 绑定页面聚焦态。

### 4.2 Android `ViewTreeObserver.OnPreDrawListener` 常驻全树扫描
- **特征**：输入框等常驻 View 在 `onAttachedToWindow` 无条件注册 `OnPreDrawListener`，每次窗口任意像素重绘都调用 `getGlobalVisibleRect(Rect())` 遍历父链并分配临时对象。
- **修复**：**按需注册**（仅在确实有待完成布局且附件高度 > 0 时注册，完成后立刻注销），预分配复用 `Rect`，遍历父链前先快检 `visibility != VISIBLE || alpha <= 0f`。

### 4.3 iOS `RichTextInputView` 键盘观察者泄漏与逐帧 `layoutIfNeeded`
- **特征**：
  - `NotificationCenter.default.removeObserver(observersArray)`：把 `[NSObjectProtocol]` 数组直接传给 `removeObserver(_:)`，Foundation 不会解包数组，导致观察者**永久泄漏**；
  - `scrollViewDidScroll` 中无条件调 `setNeedsLayout() + layoutIfNeeded() + bringSubviewToFront()`。
- **修复**：`observersArray.forEach { NotificationCenter.default.removeObserver($0) }` 且补 `deinit`；滚动中若附件未显示或 frame 未变则直接早退。

---

## 5. 多 Tab 列表行乘法 & 平板宽屏布局失真

- **多 Tab 卡片乘法**（如 Profile `ProfileFeedPagedGridList`）：横向切 Tab 若在每个垂直行里同时 `tabs.map(...)` 渲染 3 个 Tab 的完整卡片与 `Gesture.Pan()`，平板 3 列下同屏实际挂载 3× 卡片与图片。应仅渲染活跃 Tab（以及手势拖动中的相邻目标 Tab），其余 Tab 渲染轻占位。
- **聊天气泡与媒体宽度无上限**：仅按 `0.66 * contentWidth` 或 `widthPixels - pads` 在平板上会拉伸到 700–1100dp，文字极难阅读且图片解码暴涨；双端均应封顶约 `420pt/dp`。

---

## 6. iPad Split View / Slide Over / 横屏适配

1. **模块顶层固化 `Dimensions.get("window")`**
   - 弹窗/BottomSheet 若用静态 `SCREEN_HEIGHT` 做隐藏态 `translateY`，旋转（横→竖）或分屏放大后，隐藏弹窗会直接**露在屏幕底部**；横向 Pager 用静态 `SCREEN_WIDTH` 会导致整页截断错位。
   - **修复**：组件内统一改 `useWindowDimensions()`，并在 `FlatList` 横向分页器补 `getItemLayout`。
2. **竖屏锁高函数误伤 iPad 横屏**
   - `Math.max(width, height)` 与 `height >= width` 安全区保留逻辑只适用于竖屏锁定手机，必须加 `!Platform.isPad` 守卫；Android 多窗口模式下不能用 `Dimensions.get("screen").height` 替代 `window.height`。
3. **iOS 键盘遮挡坐标换算**
   - `keyboardFrameEndUserInfoKey` 是屏幕坐标系，在 iPad Split View / 悬浮键盘下必须先 `window.convert(endFrame, from: nil)` 再与 `window.bounds.maxY` 做差。
4. **工程配置一致性**
   - 核对 `app.json`（`supportsTablet`）、`project.pbxproj`（`TARGETED_DEVICE_FAMILY`）与 `Info.plist`（`UIRequiresFullScreen`、`UISupportedInterfaceOrientations~ipad`）三者一致，避免意外掉入 iPhone 缩放兼容模式或半配置状态。
