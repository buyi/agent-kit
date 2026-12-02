---
name: figma-icon-strict
description: Strict variant of figma-mcp-restore. Same cross-platform layout (safe areas, full-width column, flex chrome, Hero cover) + Figma MCP extraction (§8 metadata geometry, naming rules), PLUS §10.5 hard rule — every icon / small vector must be exported from Figma as a static SVG and stored under assets/icons; bans third-party icon libraries (lucide / heroicons / material-symbols / fontawesome / feather / tabler / phosphor / bootstrap-icons / icon fonts), emoji-as-icon, hand-drawn approximations, and any leftover figma-alpha-api.s3.* / figma.com/* asset URLs in code. Ignore StatusBar and Tab Bar—do not implement on pages. Use for Figma URLs, design-to-code, or component extraction whenever icon source-of-truth must come from Figma.
---

# 跨端布局适配 + Figma MCP 复原（本 Skill 为规则正文）

本文总结从 Figma 移动端首页落地过程中形成的**布局策略**，不绑定某一门语言实现细节，便于在 **iOS、Android、React Native、Web** 等环境中对照实现。

**规则唯一来源**：跨端布局与 Figma MCP 流程以本 `SKILL.md` 为正文；对外分享可复制本文件到仓库文档目录。

## 何时启用

- 用户提供 **Figma 链接** / `fileKey` + `node-id`，要求落地 Web 或多端、或高保真复原。
- 讨论 **安全区、全宽列、底栏贴底、主内容 flex:1、Hero 铺满** 等布局语义。
- 需要从 **Figma / metadata** 推导 **文案行数上限、省略、头像槽与行内对齐**。
- 要求 **与 Figma 实例/主组件名一致** 的抽取与命名。

## 核心约束（速记）

1. **画板是逻辑尺寸**：勿对整屏做 `屏幕/393` 类全局等比缩放；适配交给 **安全区 + 容器 + flex**。
2. **水平**：左右安全区内边距 + 主内容列 **100% 宽**（勿默认 `max-width: 393` 夹窄大屏）。
3. **垂直**：根占满可用高 → 顶栏固定 → **主区 flex:1 + min-height:0** → 底栏贴底（可用 `margin-top: auto` 推 dock）。
4. **Figma 几何**：行数真值来自 **Frame 高 + 行高 + Resize**；`get_design_context` 里的 `ellipsis` **不能**单独证明「最多 N 行」已落实。
5. **MCP 顺序**：`get_metadata` 划界 → 按类型 **小范围** `get_design_context` → 按 **10.3** 命名规则落文件 / 导出。
6. **系统壳层排除**：**StatusBar**、**Tab Bar**（含常见变体名，见 **10.3**）**不在页面中实现**；由各端系统 / 宿主壳提供。
7. **图层名标注 = 行为契约**：图层名里的说明性后缀（如"支持左右滑动""轮播""定位点""吸顶"）是**交互/能力需求**，必须按 **10.4** 解析并在实现中体现；未命中关键词表的标注**可按语义推断，但要显式列出推断项供核对**。
8. **Icon 必须来自 Figma**：所有 icon / 小矢量一律从 Figma 导出为**静态 SVG** 落盘到 `assets/icons/`；**严格禁止** 用 lucide / heroicons / material-symbols / fontawesome / feather / tabler / phosphor / bootstrap-icons 等第三方库，**严格禁止** 用 emoji 或手写"近似" SVG 代替；`get_design_context` 返回的 asset URL 约 7 天过期，必须**立即下载落盘**，代码里不得残留 `figma-alpha-api.s3.`* 这类临时 URL。详见 **10.5**。

## 1. 设计目标（与 Figma 的关系）

画板（如 393×852）只是**结构与安全区**参考，不做全局等比缩放；控件用设计稿 dp/pt/px 固定逻辑尺寸；真机差异由**安全区 + 水平/垂直填充 + Flex 分配剩余空间**消化。

## 2. 水平方向：安全区 + 全宽内容列

**目标：**内容区宽度 = **屏幕可用宽度**（在左右安全区内），与设计「贴边宽度」一致。

**通用做法：**

1. 最外层应用 **左右安全区内边距**（iOS: `safeAreaInsets.left/right`；Android: 边衬区 / 裁剪圆角 Insets；RN: `SafeAreaView` / `useSafeAreaInsets()`；Web: `env(safe-area-inset-left/right)`）。
2. 主内容列 `**width: 100%`**（或 `match_parent` / `100%`），**不再**用 `max-width: 393` 之类把大屏强行夹成窄条（除非产品明确要求「手机外框内预览」）。
3. 子模块需要与设计稿 **16** 等水平 padding 时，写在**内容列内部**，而不是用整屏比例去换算每一个控件宽度。

各端 API 对照见 **§6 速查表**。

## 3. 垂直方向：安全区 + 固定栏 + 可伸缩主区域 + 底栏贴底

**目标：**内容区高度 = **屏幕可用高度**（扣上下安全区），**不**对整列做「按 852 比例缩放」。

**推荐结构（自上而下）：**

```
ScreenRoot（高度 = 视口高度 − 上下安全区，建议 box-sizing 含 padding）
└── MainColumn（flex 纵向占满剩余高度）
    ├── 顶栏区（状态栏、导航标题等，固定高度 / intrinsic）
    ├── 主内容区（HEAVY / 大图列表等,纵向 flex 权重 1，min 高度 0）
    └── 底栏区（互动条、Tab 等，固定高度；可用 margin 顶开）
```

**要点：**

1. **根容器**明确占满可视高度（Web: `min-height: 100dvh` + `height: 100dvh` + `box-sizing: border-box`；原生：全屏约束到 safe area 底部）。
2. **主内容区**使用「**占据剩余空间**」语义：
  - Web: `flex: 1 1 auto` + `min-height: 0`（避免 flex 子项无法收缩）。
  - RN: `flexGrow: 1`, `flexShrink: 1`, `minHeight: 0`。
  - iOS: 中间视图相对顶部栈底、底部栈顶的 **可拉伸约束**（或 `UILayoutPriorityDefaultLow` 等组合）。
  - Android: `0dp` + `layout_constraintTop_toBottomOf` + `layout_constraintBottom_toTopOf` + 垂直 `spread` / `packed` 按产品定。
3. **底栏贴底且中间留白在中间**：主内容 `flex:1` 已吃满「顶栏到底栏之间」空间；若底栏是 dock+tab 两块，可对 **dock 容器**使用 `**margin-top: auto`**（在纵向 flex 里把底块推到底），主图仍在 dock 之上并随 flex 变高变矮。
  - 等价思路：底栏整体约束到 **safe area 底部**，主内容 **bottom 约束到顶栏底 / 底栏顶**。

**不推荐（与本项目结论相反）：**

- 用 `100vh/852` 对每个控件做 `calc`，再整页等比缩放。
- 主内容写死设计稿绝对高度（如 583px）又要求适配所有机型高度（除非产品明确要求固定画幅）。

## 4. 主内容区（Hero）与「像宽度一样适配高度」

当产品要求 **主图区域在垂直方向也随容器变化**（与宽度 `100%` 对称）时：

- 主容器：**在列内纵向 flex 占满剩余空间**（见上节 `flex:1` + `min-height:0`）。
- 内部图片：**铺满容器**（Web: `object-fit: cover`；RN: `resizeMode="cover"`；iOS: `UIViewContentModeScaleAspectFill`；Compose: `ContentScale.Crop`），由裁切保证观感。

## 5. 图标与资源

Icon 专项见 **§10.5**。其他资源规则：

- **尺寸**：以设计 metadata 为准（如 20×20、24×24），用固定逻辑单位实现。
- **切图**：Web 注意 CDN/临时 URL 过期；原生/RN 用打包资源或稳定 CDN。
- **裁剪**：复杂矢量可在设计稿中有多层 `inset`，实现时用等价嵌套或单图 + `clip`。

## 6. 各端实现速查（同一套语义）


| 能力    | iOS (Auto Layout)     | SwiftUI                                   | Android (XML)                 | Jetpack Compose                          | React Native                  | Web (CSS)                       |
| ----- | --------------------- | ----------------------------------------- | ----------------------------- | ---------------------------------------- | ----------------------------- | ------------------------------- |
| 左右安全区 | `safeAreaLayoutGuide` | 默认 safe area                              | `fitsSystemWindows` / Insets  | `WindowInsets` + `padding`               | `SafeAreaProvider` + `insets` | `env(safe-area-inset-*)`        |
| 全宽内容  | 左右锚 safeArea          | `frame(maxWidth: .infinity)`              | `0dp` + 左右 parent             | `fillMaxWidth()`                         | `width: '100%'`               | `width: 100%`                   |
| 全高可用  | 上下锚 safeArea          | `frame(maxHeight: .infinity)`             | 顶底约束 parent                   | `fillMaxHeight()`                        | `flex:1`                      | `height: 100dvh` + `box-sizing` |
| 中间可伸缩 | 可变高度约束                | `Spacer(minLength:0)` 间或 `LayoutPriority` | 顶底约束中间 View `0dp`             | `weight(1f)` + `heightIn(min=0)`         | `flex:1`, `minHeight:0`       | `flex:1`, `min-height:0`        |
| 底栏贴底  | 底锚 safeArea，中间 `>=`   | `VStack` + `Spacer` 或底部 `safeAreaInset`   | `constraintBottom_toBottomOf` | `NavigationBar` + `Scaffold` `bottomBar` | `marginTop: 'auto'`（flex 列）   | `margin-top: auto`              |
| 图铺满块  | AspectFill            | `scaledToFill()`                          | `scaleType=centerCrop`        | `ContentScale.Crop`                      | `resizeMode="cover"`          | `object-fit: cover`             |


## 7. 与 Figma Auto Layout 的对应关系


| Figma Auto Layout  | 跨端通用语义                                                                    |
| ------------------ | ------------------------------------------------------------------------- |
| 纵向 Frame，`Fill` 子项 | 纵向 flex 子项 **grow = 1**                                                   |
| `Hug` / 固定高        | **固定高度**或 intrinsic 高度                                                    |
| `Space between`    | 主轴 `justify-content: space-between` / RN `justifyContent:'space-between'` |
| `Gap`              | `gap` / `spacing` / `itemSpacing`                                         |
| Padding            | `padding` / `contentInsets` / `Modifier.padding`                          |


实现时优先**还原 flex 与 grow/shrink**，再把「长度」落到各平台的 dp/pt，而不是先做一套全局比例再往里塞。

## 8. 从 Figma 读取信息到多端约束（文案行数与行内槽位）

设计稿里**通常没有**与代码一一对应的「`lineClamp = 2`」字段；落地时要把 **Figma 可读的几何与文本设置** 翻译成各端的 **「行数上限 + 省略行为 + 行内槽位」**。本节只写**读取与推导方法**及**实现侧常见误判的技术原因**；具体 API 名在各栈文档中查询即可（与文首「不绑定单一语言」一致）。

### 8.1 如何从 Figma 推导「文案最多几行 / 是否省略」

**画布（Inspect）上读什么：**

1. 选中承载整段文案的 **父 Frame**，或 **已合并的 Text**（昵称与正文若分两层，需先判断设计意图是「一块文本」还是两段独立约束）。
2. 在右侧面板读取 **宽度、高度、字号（Font size）、行高（Line height，可为像素或相对字号倍数）**。
3. 看文本框 **Resize**：`Auto width` / `Auto height` / `Fixed`。若为 **Fixed height**，设计意图通常是「内容不得超过该高度」；允许行数的一阶估算为：
   N \approx \lfloor (h - \text{上下内边距}) / \text{lineHeightPx} \rfloor
   再与画板视觉核对；存在多段样式、混排字号或内嵌图标时，应对**实际参与排版的子层**分别量高。
4. **Figma 不会给出与 `maxLines` 同名的「行数」属性**；**Frame 高度 + 行高 + Resize 模式**是几何上的「真值来源」。

**协作 / 自动化（如 Figma MCP）上读什么：**

- `**get_metadata`**：节点树中各节点带 `**x` `y` `width` `height`**。文案外框 **Frame 的 height** 与 **width** 给出「在多少宽度下折行、折行后总高度上限是多少」；结合 **Text 的 fontSize / line height**（若 metadata 未带字号，需回到画布 Inspect 或 `get_design_context` 中的样式片段）反推行数。
- `**get_design_context`**：参考代码里可能出现 `text-ellipsis`、`overflow-hidden`、`h-[…px]` 等——仅作线索。代码生成器**未必**补全「多行 + 行数上限」所需的全部条件；**不能**因为出现 `ellipsis` 就推断已在实现侧落实「最多 N 行」。

**实现侧技术原因（与具体框架无关）：**

- **行尾省略**与 **行数上限**在多数平台是**两套规则**。只配置「末尾省略」、不显式限制行数时，引擎会在可用宽度内**持续换行**，行数增加，与 Figma 中「固定框高、约两行」的观感分离。

**多端语义（查各端文档落 API）：**


| 目标语义          | 实现时需同时考虑的方向                                                                                                                                                                     |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 整块最多 N 行且尾部省略 | **行数上限**与**省略样式**落在同一「文案块」展示容器上（Web 常见为 line-clamp 系组合；UIKit `numberOfLines` + `lineBreakMode`；Android `maxLines` + `ellipsize`；Compose `maxLines` + `TextOverflow.Ellipsis` 等） |
| 单行占满主轴宽度且尾部省略 | **单行不换行** + **单行省略**                                                                                                                                                            |


### 8.2 如何从 Figma 推导「头像 + 文案」行内槽位与对齐参照

**在 metadata / 画布上读什么：**

1. 在行内横向 Auto Layout 下，定位 **左侧头像分支** 与 **右侧文案分支** 的**直接父级**（同一行容器）。
2. **左侧**：读 **头像槽 Frame 的 `height`**（常为行内基准高度，如 36）；再读 内层 Ellipse / 位图 的 `width` `height` 及相对父级的 `y**`。若槽高 36、圆直径 24、圆顶 `y = 6`，则 (36 - 24) / 2 = 6，表示圆在槽内垂直居中**。
3. **右侧**：用该分支 **Frame 的 `height`、width`** 与 8.1 的字号、行高联合，反推「最多几行」是否与左侧槽高匹配。

**实现侧技术原因：**

- 行容器在交叉轴上 **center** 时，比较的是各子项的 **layout 边界盒高度**。若左侧参与布局的高度**仅为圆图直径**、右侧为**两行文本的有效高度**，则「居中」的参照与设计中的 **「槽高」** 不一致，会出现头像与文案**视觉未对齐**；根因常为 **未还原槽容器高度**，而非单纯切换 `alignItems`。

**推荐排查顺序（通用）：**

1. 用 `**get_metadata` 或画布 Inspect** 固定 **槽高、圆图尺寸、圆图在槽内 `y`**，并与右侧文案 Frame 高、8.1 行数推断**交叉验证**。
2. 实现侧先还原 **「固定槽高 + 槽内居中头像」**，再配置 **文案行数与省略**。
3. 最后调整 **行容器** 交叉轴对齐；避免在槽高未对齐前反复修改对齐枚举。

## 9. 文档维护

- **变更来源**：设计稿节点更新、安全区策略变更、是否限制最大内容宽、**§10 命名约定**变更等，应在提交说明或附录中注明版本与日期。
- **维护方式**：规则变更只改本 `SKILL.md`；若另存 Markdown 副本，须在提交说明中注明与 Skill 的差异（如有）。

## 10. Figma MCP：组件抽取与按 Figma 命名复用

与 **§1–§7、§8** 同一原则：**先还原设计语义与几何**，再落到各端 API；本节约定 **通过 Figma MCP 高保真复原** 时的 **组件边界与命名**，与布局规则一并执行。

**系统壳层（强制排除）**：**StatusBar** 与 **Tab Bar** 视为系统/宿主负责区域，**不抽取、不写进业务页面**（见 **10.3** 匹配规则与 **10.7**）。

### 10.1 总流程

从同一份 `get_metadata` 结果里**并列**解析两条线：**身份（§10.3）** 产出组件名 / 文件 / 导出；**标注（§10.4）** 产出行为 / 交互需求。两条线在 `get_design_context` 阶段合流，再进入页面组装。

```mermaid
flowchart LR
  meta[get_metadata 划界]
  name[10.3 身份解析]
  beh[10.4 标注解析]
  ctx[get_design_context 小范围]
  page[页面组装]
  meta --> name --> ctx --> page
  meta --> beh --> ctx
```



1. `**get_metadata**`：在目标 `nodeId` 子树上识别 **Component / Component set / Instance** 与仅页面级的 **Frame + 矢量**；决定哪些应抽成可复用组件、哪些留在页面。**跳过** **10.3「系统壳层排除」** 中的节点（不进入后续解析名 / 标注解析步骤）。
2. **身份解析（§10.3）**：对每个应抽取的节点，得到 **用于路径/文件/导出的解析名**（含 kebab 文件名、PascalCase 导出、必要时 `**-{nodeId}` 后缀**）。
3. **标注解析（§10.4）**：对同一批节点名里的**说明性后缀/关键词**（如"支持左右滑动""轮播""定位点""吸顶"）按关键词表匹配；未命中按语义推断并**显式列出推断项**，得到每个节点的**行为 / 交互需求清单**。
4. **抽取细节**：调用 `**get_design_context`** 时对**单节点或小 Frame** 拉取，避免整屏一次被截断；**同时按 §10.5 下载 icon / 矢量资产**（asset URL 约 7 天过期，必须立刻落盘，不得在代码里直接引用 Figma CDN）。
5. **页面组装**：同时满足身份解析（§10.3 命名）、标注解析（§10.4 行为）、几何与布局（§1–§8）；顶/底系统栏区域用安全区与主内容 flex 消化，**不**还原 **StatusBar** / **Tab Bar**。

### 10.2 Figma MCP 使用顺序（与 §8 配合）


| 步骤  | 工具                                   | 目的                                                                              |
| --- | ------------------------------------ | ------------------------------------------------------------------------------- |
| 1   | `get_metadata`（`fileKey` + `nodeId`） | 树结构、`name`、`width`/`height`/`x`/`y`、父子顺序；区分 Instance / 主结构（**§8 行数与槽位**依赖同一数据源） |
| 2   | `get_design_context`（缩小到组件或子 Frame）  | 参考实现、**asset URL**（约 **7 天**有效，落盘规则见 §10.5）                                     |
| 3   | `get_screenshot`（可选）                 | 与实现对照渐变、圆角、阴影                                                                   |


**URL → 参数**：`https://www.figma.com/design/{fileKey}/...?node-id=11418-5413` → `nodeId` 为 `11418:5413`；若 URL 为 branch 链接，使用文档规定的 **branch fileKey**。

**大画板**：先拆子节点再分别 `get_design_context`。

### 10.3 组件类型、抽取边界与命名

**类型与是否抽取：**

- **Component（主组件）**：一组件一文件（或一目录一入口），代表设计系统「源」。
- **Component set（变体集）**：以 **Set 名 + 变体属性** 映射为 **带 props 的单一组件** 或多文件子组件；变体名以 Figma 为准。
- **Instance（实例）**：文件名 / 导出符号 **优先使用实例图层在 Figma 中的 `name`**（设计师重命名实例则代码侧跟随）。
- **非实例的 Frame + 矢量**：默认 **留在页面**；若多处重复且设计已升格为 Component，则改抽主组件。

**系统壳层排除（不在页面实现）：**

以下视为 **StatusBar** 或 **Tab Bar**，在 **metadata 划界、解析名、页面组装** 全链路 **忽略**（不生成组件文件、不在页面写对应 DOM/组件；布局上仍可用 **§2–§3** 安全区与留白预留空间，但不还原 Figma 内这两块的可视 UI）。


| 排除类型          | 匹配规则（对 Figma 图层 `name` 或主组件名；**去首尾空格、比较时忽略大小写**）                                                               |
| ------------- | -------------------------------------------------------------------------------------------------------------- |
| **StatusBar** | 名为 `StatusBar`、`Status Bar`，或规范化（去空格、转小写）后为 `statusbar` / `status-bar` 且语义为系统状态栏（可与设计约定补充关键词如 `状态栏`，仍须归为此类则排除） |
| **Tab Bar**   | 名为 `Tab Bar`、`TabBar`，或规范化后为 `tabbar` / `tab-bar` 且语义为底部 **Tab** 标签栏                                           |


**命名规则：**

1. **优先级**：**实例 `name` > 主组件名**；实例无名或与主组件同名时用 **主组件名**。
2. **规范化**：去除 `\ / : * ? " < > |` 等非法路径字符；**文件路径用 kebab-case**；**代码导出标识用 PascalCase**（由 Figma `name` 按团队统一规则转写）。
3. **同名冲突**（多个 Instance 同名）：在文件名与符号末尾追加 `**-{nodeId}`**（与 URL 中 `node-id` 片段一致，如 `11418-5413`），前缀仍为可读实例名。
4. **禁止**用 `Component1` 等占位名覆盖 Figma 已有命名。

### 10.4 图层名标注 → 行为契约

设计师常把**交互/能力需求**写进图层名后缀（例如 `榜单列表-支持左右滑动`、`左右轮播banner`、`banner定位点`）。本节规定：**图层名里除了身份，还承载行为**，Agent 必须在实现里按本节解析并体现；与 **§10.3（身份/命名）**、**§8（文案/几何）** 并列为从 `get_metadata` 推导实现需求的三条线。

#### 10.4.1 解析规则

1. **分隔符识别**：`-` / `｜` / `/` / 括号 `()` / 以及**直接拼接**（关键词前缀或后缀直接连身份名，如 `左右轮播banner`、`banner定位点`）。
2. **拆分**：`<身份名>` 用于 **§10.3** 命名（生成文件 / 导出标识），`<标注>` 用于行为需求；**生成代码标识符时剥离标注后缀**，不参与 kebab / Pascal 转写（如 `榜单列表-支持左右滑动` 的导出标识为 `RankList`，不是 `RankListSupportHorizontalScroll`）。
3. **同身份名 + 不同标注** 视为**行为 Variant**，**不**当作 **§10.3** 的同名冲突（不强制追加 `-{nodeId}`）；由行为差异落到 props 或不同子组件。

#### 10.4.2 开放式推断（与严格字典相对）

1. Agent **可**按语义推断未命中关键词表的标注含义（中文 / 英文 / 混写均可）。
2. **必须**在实现产物（代码注释、PR 描述或 Agent 回复）里**显式列出所有推断项**，格式建议：
   ```
   图层名 → 推断的行为 → 对应实现 / 需要确认的点
   ```
   让用户逐条核对。
3. 核对后的新关键词**回写到 10.4.3 关键词表**，让表随项目生长；未核对前不得默默落码。

#### 10.4.3 基础关键词表（初稿，可扩）


| 关键词（及常见别名）                        | 代码语义                                         | 各端实现参考                                                                                                                       |
| --------------------------------- | -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `左右滑动` / `水平滑动` / `支持左右滑动`        | 水平滚动容器                                       | Web `overflow-x:auto` + `scroll-snap`；RN `horizontal` ScrollView / FlatList；iOS `UICollectionView` 水平 flow；Compose `LazyRow` |
| `上下滑动` / `纵向滑动`                   | 垂直滚动容器                                       | 各端默认 ScrollView / `overflow-y:auto` / `LazyColumn`                                                                           |
| `轮播` / `左右轮播` / `自动轮播`            | Carousel / Swiper（默认 autoplay + loop + 触摸暂停） | Web Swiper / Embla；RN `react-native-reanimated-carousel`；iOS `UIPageViewController`；Compose `HorizontalPager`                |
| `定位点` / `指示器` / `分页点`             | Pagination dots，需与最近的 `轮播` / `左右滑动` 容器绑定     | 各端分页指示器组件                                                                                                                    |
| `吸顶` / `置顶` / `sticky`            | 滚动时悬停顶部                                      | Web `position: sticky`；iOS pinned section header；Compose `stickyHeader`                                                      |
| `吸底` / `固定底部`                     | 滚动时悬停底部 / 底栏贴底（见 **§3** `margin-top: auto`）  | 各端底部固定栏                                                                                                                      |
| `下拉刷新`                            | PullToRefresh                                | Web 自实现；RN `RefreshControl`；iOS `UIRefreshControl`；Compose `PullRefresh`                                                     |
| `上拉加载` / `加载更多`                   | 触底回调 / 无限滚动                                  | 各端 `onEndReached` / `onScroll` 触底                                                                                            |
| `固定` / `不滚动`                      | 该块不参与父滚动容器                                   | 独立容器 + 不设 overflow                                                                                                           |
| `占位` / `骨架屏`                      | Skeleton / Placeholder 状态                    | 各端骨架组件                                                                                                                       |
| `前 N 名` / `第一列` / `第二列` / `第 N 列` | 数据分段 / 分列渲染依据                                | 给列表容器提供 `itemsPerColumn` / `chunkSize`                                                                                       |


#### 10.4.4 与 §10.3、§8 的关系

- **§10.3** 负责**命名 / 身份**，**§10.4** 负责**行为 / 能力**，**§8** 负责**几何 / 文案**；三者**相互独立**但同源于同一份 `get_metadata` 结果。
- **冲突处理**：当标注与几何矛盾（例如标注写"左右滑动"但 Frame 宽度实际能容纳全部内容），**以标注优先**（因为它是设计师的显式需求），并把几何差异作为**推断项**列出供确认。

#### 10.4.5 截图示例解读（开放推断模式）

以实际图层树为例（顶部 tab → 榜单 → 轮播 → 聚合内容）：


| Figma 图层名               | 身份（§10.3）                          | 行为（§10.4）                       | 推断项（需核对）                   |
| ----------------------- | ---------------------------------- | ------------------------------- | -------------------------- |
| `顶部tab`                 | `TopTab`                           | 默认不滚动                           | 若横向超出是否降级为左右滑动？            |
| `榜单`                    | `RankSection`                      | 容器                              | —                          |
| `榜单列表-支持左右滑动`           | `RankList`                         | 水平滚动容器                          | 是否需要 `scroll-snap` 对齐每列？   |
| `第一列-前3名` / `第二列-4名～6名` | `RankColumn`（行为 Variant）           | 每列 3 项的分列数据结构                   | 前 3 名是否需要特殊样式（奖牌 / 放大）？    |
| `左右轮播banner`            | `Banner`                           | Carousel                        | autoplay 间隔、是否 loop、触摸是否暂停 |
| `banner定位点`             | `BannerIndicator`                  | Pagination dots（绑定上一个 `Banner`） | 指示器样式、位置                   |
| `聚合内容` / `内容列表左右滑动`     | `AggregateSection` / `ContentList` | 水平滚动列表                          | 项目间距、是否懒加载                 |


**注意**：顶部 tab **不**属于 **§10.3** 的系统壳层排除（壳层排除指底部 Tab Bar 和顶部 StatusBar），按业务组件正常实现。

### 10.5 Icon / 矢量资源抽取与落盘

与 **§10.3 身份线**、**§10.4 行为线**、**§8 几何线** 并列，本节是**资产线**：所有 icon / 小矢量必须**一对一**从 Figma 导出为静态 SVG，任何替换必须显式声明。

#### 10.5.1 识别规则（哪些节点算 icon）

- 图层名含 `icon` / `图标` / `ic-` / `ic_` / `IC/` 前缀
- 节点类型为 `VECTOR` / `BOOLEAN_OPERATION`，或 `FRAME` 下全部子节点为矢量且尺寸为典型值（12 / 16 / 20 / 24 / 28 / 32 / 40 / 48）
- Figma 已配置 **Export Settings**（设计师显式标记导出）
- 身份在业务场景为"装饰性图形 / 状态指示 / 按钮前缀 icon / 导航 icon"
- **不算 icon**（另走 §5 切图或独立资产）：插画 / illustration / 大图 banner / 照片 / logo

#### 10.5.2 严格禁止清单（硬规则）

- **不得引入 icon 库**：`lucide-react` / `@heroicons/react` / `react-icons` / `@mui/icons-material` / `@fortawesome/`* / `feather-icons` / `bootstrap-icons` / `@tabler/icons-`* / `@phosphor-icons/`* 或任何 icon font（Material Icons font、FontAwesome CSS 等）。
- **不得用 emoji** 代替 icon（如 `🏠` `👤` `⭐` `🔍` `📌` `❤️` 等）。
- **不得手写"近似" SVG**、占位方块、CSS `::before + content`、border 拼图形替代真实 icon。
- **不得把 asset 临时 URL 直接写进代码**：`figma-alpha-api.s3.`* / `figma.com/...` / localhost 预览链接等，过期后会 404。

#### 10.5.3 导出与落盘流程

1. **从哪取**：`get_design_context` 返回的 asset URL（矢量节点 Figma 默认给 SVG；位图 icon 降级取 PNG @1x/@2x/@3x，命名对应加 `@2x` `@3x` 后缀）。
2. **立即下载**：asset URL 约 **7 天**有效，必须在本轮生成代码前用 `curl` / `fetch` / 对应脚本下载到仓库本地，**不得延迟**。
3. **落盘路径**：默认 `assets/icons/{kebab-icon-name}.svg`；项目无 `assets/` 目录时按项目约定（如 `public/icons/`、`src/assets/icons/`、`resources/drawable/`），同一任务内保持一致。
4. **命名**：从 Figma 图层 name 转写——去掉 `icon-` / `ic_` / `IC/` 前缀后 kebab-case，如 `icon-home-filled` → `home-filled.svg`、`IC/arrow/right` → `arrow-right.svg`；同名冲突追加 `-{nodeId}`（与 **§10.3** 命名规则一致）。
5. **SVG 清理**（推荐）：
  - 移除 Figma 生成的空 `<g>` / 未被引用的 `<defs>` / 绝对 `width` `height`（尺寸由引用处容器控制）；
  - 保留 `viewBox`；
  - **单色** icon 可把 fill 替换为 `currentColor` 以跟随文字颜色 / 主题色；
  - **多色 / 品牌色** icon 保持原 fill，不要强行改色。

#### 10.5.4 引用方式（静态 SVG 模式）


| 端                | 推荐引用                                                                                                                           |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| **Web**          | `<img src="/assets/icons/home.svg" alt="首页" />`（简单场景）；或 sprite `<svg><use href="/assets/icons/sprite.svg#home" /></svg>`（项目自定） |
| **React Native** | `react-native-svg` 的 `SvgUri` / `SvgXml`，或用 `@svgr/cli` 转成组件引用                                                                 |
| **iOS**          | 放 Asset Catalog（Xcode 12+ 支持 SVG） → `Image("home")`                                                                            |
| **Android**      | `res/drawable/` 作 Vector Drawable（用 `svg2android` 或 Android Studio Import Vector Asset）                                        |


#### 10.5.5 导出失败的降级（而非偷换库）

拿不到 asset URL（节点非矢量 / Figma 未开 Export Settings / 网络失败 / MCP 返回不含资产）时：

1. **不得**切到第三方 icon 库或 emoji；
2. 在代码中插入占位：
   ```
   <svg viewBox="0 0 24 24" aria-label="TODO: missing icon {name}"></svg>
   ```
3. 在 PR / Agent 回复里**显式列出**所有缺失 icon，格式：
   ```
   图层名 → nodeId → 缺失原因 → 建议（回到 Figma 开启 Export Settings / 设计师补矢量）
   ```
4. 由用户核对后再补导出；**禁止**未经确认就偷换为 `lucide` 等库。

### 10.6 页面组装时

1. 根据 `**get_metadata`** 列出本页 **Instance**（`name` + 可选 `node-id`）。**从列表中剔除** **10.3 系统壳层排除**（**StatusBar**、**Tab Bar**）；**页面不实现**这两类 UI（不 import、不写等价结构）。
2. **布局**：遵守 **§1–§7**；**文案行数、头像槽**等遵守 **§8**；**行为 / 交互**（滚动、轮播、吸顶等）遵守 **§10.4** 的解析与推断清单；**不要把整屏绝对定位**不经映射直接贴进业务根（先映射为列 / flex 语义）。顶/底系统栏区域用安全区与主内容 flex 消化，**不**用业务组件还原 **StatusBar** / **Tab Bar**。**Icon / 小矢量**：必须源自 **§10.5** 导出的静态 SVG 文件，不得在页面里引入第三方 icon 库或 emoji。

### 10.7 Code Review 检查项

- 命名与 Figma 可追溯？同名实例已加 `-{nodeId}`？（§10.3）
- 布局与几何与 metadata 一致？（§1–§8）
- StatusBar / Tab Bar 未在页面实现？（§10.3）
- 图层名标注的推断行为已列出供核对并回写关键词表？（§10.4）
- Icon 全部来自 Figma 导出的 SVG，无第三方库 / emoji / 手写近似？（§10.5）
- 代码无 `figma-alpha-api.s3.`* / `figma.com/...` 临时 URL，资产已落盘？（§10.5.3）
- 缺失 icon 已 TODO 占位并显式列出？（§10.5.5）

*规则根据当前 HTML 落地页的布局结论整理，可作为 iOS / Android / RN / Web 实现时的统一对齐说明。*
