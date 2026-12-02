# RN 百分比高度进不了虚拟化列表 cell：双层嵌套水平 pager 高度塌 0

**日期**：2026-07-14 · **项目**：`/Users/buyi/yongyue/leap_loopit_rn` · **fix commit**：`d39963139`

## 症状

- Trend 顶 Tab（发现页 tab2 内嵌榜单）内容区永远"空白/骨架"，但同一套组件（`ChartDatePage`/`ChartListView`/`useChartState`）在 Top Chart 详情页（`ChartDetailScreen`）完全正常——"两个地方理论上没区别"。
- 日志证明**数据链全通**：`useFeedFlowState load success 15 条` → `ChartListView kind=loaded` → 连 `ChartRow rank=1` 的 renderItem 都执行了——"日志说画了、眼睛说没有"。
- 骨架（loading 分支的普通 View 树）反而看得见——迷惑性极强。

## 环境/上下文

- RN 0.81（Fabric）+ FlashList v2；结构 = 外层 Explore 水平 `FlatList` pager（tag 页）cell 内再嵌一层日期水平 `FlatList` pager，日期页容器 `height: "100%"`。
- 对照组 ChartDetailScreen：同样的内层 pager + `height:"100%"`，但 pager 直接挂在 screen 根（单层），工作正常。

## 根因

`height:"100%"` 要求父容器有**确定高度**；而**水平 FlatList 的 cell 在交叉轴（竖向）是 wrap-content 语义**——cell 高度由内容决定，不会把列表高度传给孩子。于是：页容器问 cell 要"100% 基准"，cell 等页容器撑高自己 → **循环依赖，Yoga 解析为 0**。

- 决定性证据：给页内容包 `View flex:1 collapsable={false}` + `onLayout` 探针，实测 `w=393, h=0`。
- 单层为什么碰巧能用：父链短一层时 RN/Yoga 的 stretch 恰好把 flex 高度捅进 cell——**百分比高度写在虚拟化列表 cell 里本来就是未定义行为**，单层侥幸，双层嵌套引爆。
- 为什么骨架可见而 FlashList 不可见：骨架是普通 View（Android 零高父下仍可能溢出绘制）；FlashList 严格按测量视口渲染，视口 0 高 → 只跑测量用的首行 renderItem，不上屏。

## 修复

不依赖跨 cell 的百分比/stretch 传递——**pager 容器 `onLayout` 实测高度，renderPage 页容器直接用真实像素定高**（横向 pager 库的标准内部做法）：

```tsx
const [pagerHeight, setPagerHeight] = useState(0);
// pager 容器: onLayout={(e) => setPagerHeight(Math.round(e.nativeEvent.layout.height))}
// renderPage: <View style={[styles.page, pagerHeight > 0 ? { height: pagerHeight } : null]}>
```

## 验证

- 探针（DatePage 状态/ChartListView 分支/ChartRow 首行/PageLayout 几何）四层对齐定位后撤除；
- 真机用户肉眼确认 Trend 榜单渲染；tsc/167 测试全绿。

## 预防

1. **虚拟化列表（FlatList/FlashList）cell 里的子树永远不要用 `height:"100%"`/依赖 stretch**——横向 pager 的页高度一律实测像素或显式常量。
2. "同组件 A 处正常 B 处空白"优先怀疑**宿主容器几何**而非数据/状态——一发 `onLayout` 几何探针比读十遍业务代码快。
3. 排查顺序模板：数据到了吗（service 日志）→ 分支对了吗（view state 探针）→ 画了吗（renderItem 探针）→ **看得见吗（onLayout w/h 探针）**——四层各自独立，缺一层就会误判。
4. 真机排查时若在录屏/投屏，logcat 会被 CompositionEngine 噪音冲爆——用 `logcat -s ReactNativeJS:*` 后台流式落盘，别用 `-d` 快照。

**关键词**：height 100%, percent height, FlatList cell, FlashList v2, horizontal pager, nested pager, wrap-content cross axis, Yoga 循环依赖, h=0, 空白页, 骨架可见列表不可见, onLayout 探针
