---
name: loopit-game-triage
description: Use when triaging a Loopit AI-generated share game (share.loopit.me/game/<id>) that misbehaves on mobile but works on web — symptoms like 手机端点击无反应/黑屏/白屏/没画面/没人物舞动/没声音/只有声音/保存按钮失灵/replay不灵/打不开. Pulls the game's built bundle from S3, beautifies it, and root-causes the bug against a catalog of known failure patterns.
---

# Loopit 问题游戏排查

## Overview
Loopit 的 share 游戏是 **AI 生成的 React DOM playable**（React + framer-motion + Tone.js，部分用 react-three-fiber / Pixi；无统一引擎），跑在 RN WebView / 移动浏览器里。绝大多数线上故障的共同根因是：**codegen 把「桌面 Chrome 能跑」当验收线，生成了在移动端注定失败、且无任何兜底的代码**。本 skill 把"抓取→反编译→对照已知失败模式定位根因"的流程固化下来。

核心心法：**症状先查目录命中哪一类，再去 bundle 里验证证据，别从零猜。**

## 何时用
- 有人甩来一个 `share.loopit.me/game/<id>` 链接 + 一句症状（"网页流畅手机不行"）
- 批量排查一张 case 表（内容id / Link / 问题描述）
- 要给出根因 + 修复 + "谁修"（生成层模板 / SDK / 单游戏重生成）

## 流程（4 步）

### 1. 抓取 bundle（S3）
```bash
# 默认落到 ~/yongyue/loopit-detect/<日期>/<game-id>/，可用 LOOPIT_TRIAGE_ROOT 改
~/.claude/skills/loopit-game-triage/fetch-game.sh <game-id|share-url>
```
脚本链路：`project_share` API 拿 `index_url` → 反推 S3 路径 → `aws s3 sync`（profile=`default`，bucket=`leap-workspace-shared-prod`）→ `prettier` 美化出 `assets/index-*.beautified.js` → 写 `meta.json`。
- **profile 必须 `default`**（`aws-cn` 访问不到该 bucket）。
- org_id 优先从 `code/data/<org>/`，回退 `users/loopit/<org>/`（新版 capture 格式）。
- ID 必须是完整 UUID（8-4-4-4-12）；截图常掉字符 → API 404，先核对。

### 2. 侦察技术栈
读 `index.html`（看外链 vendor：react-stack / framer-motion / tone / three-stack / pixi），`grep` beautified bundle 定位关键 anchor，再 Read 周边行。常用 anchor：
`video`, `.play(`, `muted`, `AudioContext`, `Tone`, `playAutoPlay`, `useGLTF`, `Environment`, `preset`, `Suspense`, `fallback`, `ErrorBoundary`, `Canvas`, `dpr`, `onClick`, `onPointer`, `setPointerCapture`, `dispatchEvent`, `toDataURL`, `createFromOptions`, `criticalLoaded`, `startGame`。

### 3. 对照失败模式目录（见下）→ 定位根因 + 证据(file:line) + 修复 + 谁修

### 4. 对抗式验证 + 记录
**必做**：对每个 critical/high 根因，再独立读一遍 cited code 试图**推翻**它（W3C/浏览器语义、是否真的 gate、是否被吞）。本目录里 `setPointerCapture 抢 click`、`后处理黑屏` 都曾被验证推翻——**别把"代码长这样"当成"症状由它引起"**。
记录见「飞书回填」。

## 症状 → 最可能根因 速查

| 症状 | 最可能类别 |
|---|---|
| 桌面流畅，手机点击无反应 / 黑屏 / 没画面 / 没人物舞动 / 有声没画 | A 媒体自动播放 或 B 3D 资源（看是否有 video.play / useGLTF / Environment） |
| 打开就黑屏 / 白屏 / 画面不显示 | B 3D 资源（Environment 远程 HDR、draco-GLTF 无解码器、fallback=null） |
| 能点击但没画面、后面黑屏 | B（Suspense 不 resolve，DOM 覆盖层仍可点） |
| 没有声音 / 只有声音 | C 音频/内容（多为 by-design 或 init 失败，先确认管线是否健壮） |
| 保存按钮失灵 / 开始按钮点不动 / replay 不灵 | D 绕开 SDK（手写浏览器 API / 无人监听的事件）— 注意先验证非指针误判 |
| 拖拽卡顿 | E 性能（粒子/dpr/后处理无移动降级） |
| 打不开 | D 启动绕开 SDK 或 B 资源加载失败 |

## 已知失败模式目录（6 类）

**A. 媒体自动播放（unmute→play 吞异常）** — 桌面正常手机死
- 标志：`media.muted=false; media.play().catch(console.warn)`，且 **UI 进度 gate 在 `play().then()` 里**。移动端有声 play() 被策略拒 → 静默吞 → 画面/状态机永久卡。video 常作 Pixi/canvas 纹理源。
- 修复：muted-first 播放（移动端必过），成功后再 unmute；UI 与 play() 解耦；失败给可见重试。谁修：**生成层模板**（禁此范式）。

**B. react-three-fiber 3D 资源（命中最广）** — 黑屏/没画面/没人物舞动
- B1 `<Environment preset="…">` 运行时从 pmndrs 第三方 CDN 拉 HDR，移动端拉不到 → Suspense 永不 resolve。
- B2 巨型未压缩 GLTF / 声明 `KHR_draco_mesh_compression` 但裸 `useGLTF` 无 DRACOLoader → 解码失败/OOM/抛错。
- B3 `Suspense/ErrorBoundary fallback={null}` → 失败就静默黑屏，无报错无重试。
- B4 `<Canvas>` 无 `dpr` 上限 / 无 gl 配置 → 移动端 2~3x DPR 重渲染 GPU 过载。
- B5 `transmission` 玻璃材质没 envMap 几乎全透/黑帧。
- 修复：Environment 用本地 HDR；GLTF 构建期压缩+注入 decoder；fallback 非空；Canvas `dpr={[1,2]}`+gl 配置+移动降级。谁修：**生成层模板**。

**C. 音频/内容** — 没声音/只有声音
- 先确认 SDK 音频管线是否健壮（首手势 pointerdown/touchstart 解锁、AudioContext resume、autoPlay 无 TTL 重试、NotAllowedError 重试**而非吞**）。健壮则多为：无音频资源（by-design 无声玩具）/ bgm 做太弱 / sfx 仅交互触发 / 设备静音。"只有声音"常是视觉侧 init（如 MediaPipe WASM）失败被 `catch(console.error)` 吞、白遮罩永久盖屏。谁修：内容侧/单游戏重生成；init 吞异常归生成层。

**D. 绕开 SDK 的交互/平台能力** — 按钮失灵/打不开
- 标志：保存用 `canvas.toDataURL → <a download>.click()`（RN WebView 里 no-op）；启动用 `window.dispatchEvent(CustomEvent("loopit-start-game"))` 但**全 bundle 无人监听**；没调 SDK 的 `media.saveImageToPhotosAlbum` / `context.startGame()`。
- 修复：平台能力只走 SDK API。谁修：单游戏重生成 + 模板加白名单约束。

**E. 性能** — 拖拽卡顿
- 标志：粒子数无上限（如 `*4`=20万点）、`EffectComposer/Bloom/DepthOfField` 无移动降级、`autoRotate` 每帧全量重绘、Canvas 无 dpr 上限。
- 修复：`dpr={[1,1.5]}` + 砍粒子 + `frameloop="demand"` + 移动端关后处理。

**F. 外部资源直链** — 黑屏
- 标志：关键媒体 `<video src>` 写死指向 `raw.githubusercontent.com` 等非白名单 CDN，错误 MIME(`application/octet-stream`)+CSP sandbox 被移动端 WebView 拒；不在 SDK critical 清单、无 onError。
- 修复：资源本地化进 assets + 官方 CDN 正确 MIME + 进 critical + onError 兜底。

> 完整版（含每条修复代码片段 + 构建期硬门）：`~/yongyue/loopit-detect/analysis/codegen-guidelines.md`，已同步飞书「技术方案」节点。

## 批量分析（多个游戏）
游戏数 ≥ 几个时，用 **Workflow** fan-out：每游戏一个 agent 按本目录分析（schema 输出 gameId/category/rootCause/evidence/fix/layer/whoFixes/confidence），每个高危根因再起一个 verify agent 对抗式复核，最后一个 synthesis agent 按类别聚类、判系统性 vs 个例。参考 `~/yongyue/loopit-detect/analysis/batch_result.json` 的结构。

## 飞书回填
case 表多为 **sheet**（wiki 链接先 `wiki spaces get_node` 解析出 `obj_type=sheet`）。
- 读结构 → 定位「原因&解决方案」列（D 列）→ 行号↔game-id 映射 → `sheets +write --range "<sheetId>!D3:D19"` 批量写。
- 单元格格式：`1. 原因：… \n\n 2. 修复：…`；被推翻的标 `⚠️ 已推翻，需真机复查`；by-design 标 `✅ 非缺陷`。
- 出报告文档：`docs +create --markdown`（用 Python subprocess 传 markdown，避免反引号被 shell 执行）→ `wiki +move --obj-type docx --obj-token <id> --target-space-id <sid> --target-parent-token <node>` 挂到目标节点。
- 需要 scope：`sheets:spreadsheet:read` + `:write_only` + `sheets:spreadsheet.meta:read`（拿 sheet_id），写文档另需 docx 域；缺则 `lark-cli auth login --scope "…"`（user 身份）。

## 常见坑
- **profile**：只能 `default`，别用 `aws-cn`。
- **ID 掉字符**：截图里 UUID 第一段不足 8 位 → API 404，先核对完整 ID。
- **org 路径两种格式**：`code/data/<org>/` 与 `users/loopit/<org>/`，脚本已兼容。
- **shell 反引号**：md 含大量反引号，写飞书/传 --markdown 用 Python subprocess，别用 `"$(cat)"`（会被当命令执行）。
- **别静默吞**结论：很多"症状"是异常被 `console.warn/error` 吞掉 + UI gate 在失败路径上，桌面宽松→正常、移动严格→死。
- **验证再定级**：注释/代码形态 ≠ 症状成因；高危根因必须独立对抗复核（有先例被推翻）。
