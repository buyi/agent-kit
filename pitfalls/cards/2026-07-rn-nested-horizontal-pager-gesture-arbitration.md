# RN 嵌套同向水平 pager 的手势分配无法在 JS 层仲裁：两条 JS 路线实测判死

**日期**：2026-07-15 · **项目**：`/Users/buyi/yongyue/leap_loopit_rn` · **场景**：Explore 外层 tag pager（horizontal FlatList）⊂ Trend 内层日期 pager（horizontal FlatList）

## 症状

- 产品要求「内层在最左/最右页朝外挥才切外层子 tab，中间页横滑只翻内层页」。
- 现状：快速长距离 fling 在**任意内层页**都会被外层 pager 抢走切 tab（双消费），同时内层冒假 momentum 产生跳变 page_commit（如 1→3、0→1——不是真翻页，是外层 cell 位移引发的假事件读数）。

## 实测判死的两条 JS 路线

### 路线一：PanResponder capture 仲裁（`useEdgeSwipeCapture`）

在 pager 区包 PanResponder，`onMoveShouldSetPanResponderCapture` 判定「边缘页+朝外+横向占优」时抢手势。**真机结果：几乎从不触发**。

根因：RN 触摸管线时序——Android 原生 `onInterceptTouchEvent` 在触摸到达的同帧同步判定（外层 HorizontalScrollView 超过 touchSlop 即拦截），而 PanResponder 的判定要等触摸事件跨桥到 JS 线程、跑完回调、再回头调 `setJSResponder`——晚 1-2 帧。快速手势下 JS 表态时原生已分配完毕。**JS capture 对原生 ScrollView 的手势竞争必输。**

### 路线二：外层 scrollEnabled 门控（事前开关代替事中抢夺）

`外层 scrollEnabled = Trend中间页 ? false : true`，指望"边缘页放行时方向选择性由原生 child-first 分发免费提供"。**真机结果两个新坑**：

1. **边缘页放行窗口内，向内快 fling 照样被外层抢**——RN 的 HorizontalScrollView 拦截判定不看方向（不像 ViewPager2 有 canScrollHorizontally(direction) 让渡），只看横向位移；"朝内挥内层能滚所以内层赢"仅对慢速手势成立。
2. **外层恒锁后更糟：横滑被行内 Touchable 吞成 tap**（3 次复现，750px 横滑 → item onPress → 误入 L3）。机制：以前外层拦截手势时会给子树发 ACTION_CANCEL 取消 Touchable 的 press；锁死后无人拦截无人取消——**内层 pager 自己竟然不拦**（见下一条）。

### 附带发现：内层 pager 手势拦截方向不对称

复盘全部实录：内层日期 pager 成功翻页的全部是右挥（250→800），左挥（900→150）从未被内层赢过（一直被外层消费，"翻页"假象来自假 momentum 读数）。嵌套结构里子 ScrollView 的拦截行为远比想象的不可靠。

## 结论 / 修复方向

- **嵌套同向 pager 的手势让渡只能在原生层做**：react-native-pager-view（ViewPager2/UIScrollView 的嵌套滚动协商内建「内层边缘放行」方向性语义）或 react-native-gesture-handler（原生识别器 + waitFor/simultaneousHandlers 声明式关系）。JS 层修补（PanResponder / scrollEnabled / 事后弹回）全部绕不开原生管线先分配的事实。
- 迁移前的正确铺垫是**状态层收敛**（单光标+唯一 commit 写入口+时序日志），让"换容器"缩为"换 commit 触发源（momentum 猜页 → onPageSelected）"，时序日志流水即换容器的行为等价验收基线。

## 验证 / 证据

- 对照实验三组（同款 900→150 注入手势）：外层开 → 抢走切 tab；外层锁 → item 误 tap；恢复开 → 复现抢走。变量唯一锁定 scrollEnabled。
- 时序日志：`adb logcat -s ReactNativeJS:* | grep playable-Trend`（page_commit/edge_swipe 事件流水）。
- 回滚验证：git checkout 后 tsc 189 恒等 / 190 测试绿 / 真机 pill 切页正常。

## 预防

1. 设计嵌套同向滚动交互时，先问「让渡语义谁提供」——RN 裸 ScrollView 之间**没有**方向性让渡，需要就直接选 pager-view/GH，不要先写 JS 仲裁再"不行换原生"（两次实现两次验证）。
2. `scrollEnabled=false` 不只是"不滚动"：它把该层从手势拦截链摘除，原本由它的拦截间接提供的 ACTION_CANCEL（保护子级 Touchable 不误触发）一并消失——锁滚动可能放大点击误判。
3. 验证嵌套手势必须**双向+双速**都测（慢拖/快挥 × 向左/向右）：本例内层拦截方向不对称，单方向验证会得出完全错误的结论。
4. `adb input swipe` 注入手势事件稀疏，与真手指行为有差异——手势类结论下判前留意注入 artifact（本例三次复现+对照组才定案）。

**关键词**：nested pager, horizontal FlatList, PanResponder capture 必输, onInterceptTouchEvent, scrollEnabled false 误 tap, ACTION_CANCEL, 双消费, 假 momentum, edge swipe, ViewPager2 NestedScrollableHost, pager-view, 方向不对称

## 后记：pager-view 落地验证（2026-07-15 当日）

结论段的方案 A（react-native-pager-view）当天落地并验收通过，补充三个实战要点：

1. **只换外层不够**：pager-view 的根是 `NestedScrollableHost`，但其让渡判定（`canScrollHorizontally`）只认 host 的**直接子滚动体**（源码注释明说 "immediate and only child"，多层嵌套是 known limitation）。外层换完后中间页快 fling 仍被 ViewPager2 抢（真机实锤）。**内层同向 pager 必须也换 pager-view**——内层 PagerView 自带 host 包裹，外层拦截时它代答"我还能滚"，让渡链才通。
2. 验收结果（对照实验同款手势）：中间页双向快 fling → 各一条干净 page_commit 一次一页，无切 tab 无误 tap；边缘外挥 → 原生放行切相邻 tab；假 momentum 绝迹（onPageSelected 离散页码取代 offset 猜页）。JS 仲裁层（PanResponder hook + 回调链）验收后整体删除。
3. 迁移成本实测：Expo 54 bare（手工维护 android/，**严禁 prebuild**）+ expo-autolinking：`npx expo install react-native-pager-view` + JDK17 gradle 增量构建 1m20s + `adb install -r` 原地升级保登录态。状态层若已收敛（单光标+唯一 commit 写入口+时序日志），容器替换正文只是「commit 触发源 momentum→onPageSelected + children map + 懒挂载守卫（±1 挂载挂过保留）」，两个 pager 合计净删 ~250 行机械补偿代码（320ms verify/retry/token-latch/offset 镜像/首屏 scroll 守卫全体退役）。

**教训收束**：第 1 条预防（"需要让渡就直接选 pager-view，不要先写 JS 仲裁"）已由完整闭环验证——JS 路线两次失败 + 原生路线一次通过。
