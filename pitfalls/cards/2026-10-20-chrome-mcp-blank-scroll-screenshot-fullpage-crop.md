# Chrome MCP 滚动后截图空白：用 fullpage + DOM 坐标裁剪（截图是 1/4 缩略图且右侧留白）

- **日期**：2026-10-20
- **项目**：qiangge 本地 Workbench UI（http://127.0.0.1:4173/）
- **关键词**：chrome-mcp, use_browser, screenshot, scrollIntoView, blank screenshot, fullpage, getBoundingClientRect, PIL crop, devicePixelRatio, viewport, DOM vs screenshot

## 症状

在 Chrome MCP 会话里先执行 `showRun(...)`，再 `scrollIntoView({block:'start'})` 滚到 `#detail-harness`，随后截图得到 1800×675 的**纯白图**；重复截图仍然空白。但同一时刻：

- `eval` 能读到 `caseShown: true`；
- Markdown 快照里能看到完整的 Harness 表；
- DOM 几何正常：`scrollY=1408`、`#detail-harness` 的 `top=0`、`height=1692`；
- 页面 `body.scrollHeight=3663`，视口 `innerHeight=684`。

所以不是前端没渲染，而是截图路径在滚动后没有拿到已绘制内容。

## 上下文

- 用 `mcp__plugin_superpowers-chrome_chrome__use_browser` 的 `navigate` / `eval` / `screenshot`。
- 页面是 `src/access/ui.ts` 生成的长单页，Harness 面板在首屏下方约 1400 CSS px。
- 需要视觉确认“摘要、七段时序、Preflight、Fixture、检查项、模型交互、Artifacts”面板，而不是只看 DOM 文本。

## 根因

当前 Chrome MCP 会话的**视口截图在滚动后返回空白**（compositor/截图时序问题），但 `fullpage: true` 截图仍能拿到内容。注意 fullpage 图不是 1:1：

- fullpage 文件：896×1800；
- 页面 CSS：1824 宽、3663 高；
- 实际内容只占左侧约 430 px，右侧是白边；
- 有效缩放约 `430 / 1824 ≈ 0.236`（接近 1/4）。

直接把 fullpage 图当正常截图看会误判“页面只有左半边”；按 CSS 坐标直接裁剪也会错位。

## 修复 / 可靠取图步骤

1. 用 DOM 取绝对坐标，不要猜：
   ```js
   (() => {
     const h = document.getElementById('detail-harness');
     const r = h.getBoundingClientRect();
     return JSON.stringify({
       scrollY: window.scrollY,
       docTop: r.top + window.scrollY,
       height: r.height,
       width: r.width,
       bodyHeight: document.body.scrollHeight,
       bodyWidth: document.body.scrollWidth,
       innerHeight: window.innerHeight
     });
   })()
   ```
   `eval` 返回对象会显示 `[object Object]`，必须显式 `JSON.stringify`。

2. 用 `screenshot` 的 `{ "fullpage": true, "path": "/tmp/page-full.png" }` 拿完整页面。

3. 计算 fullpage 图的有效比例。可用图像墨迹边界：页面实际内容底边约 894 px，对应 `bodyHeight=3663`，比例约 `0.244`；横向可用 `main` 宽度与内容像素宽度校准。本例 Harness 面板：
   - CSS `docTop=1408` → 图像 `y≈330`；
   - CSS `height=1692` → 图像 `height≈408`；
   - 裁剪 `(78, 330, 372, 738)`。

4. 用 Pillow 裁剪并放大：
   ```python
   from PIL import Image
   im = Image.open('/tmp/page-full.png').convert('RGB')
   crop = im.crop((78, 330, 372, 738))
   crop.resize((crop.width * 3, crop.height * 3), Image.Resampling.LANCZOS) \
       .save('/tmp/panel-3x.png')
   ```

5. 再读 `/tmp/panel-3x.png` 做视觉确认。

## 验证

裁剪放大后能清楚看到 `Harness 结果`、`概要`、`时序账本`、`Preflight 合同`、`Fixture 隔离`、`检查项`、`模型交互`、`Artifacts`，且各表行与 DOM 文本一致。说明空白视口截图是工具路径问题，不影响页面本身。

## 预防

- **截图空白但 DOM 有内容**：先判工具问题，不要宣称前端坏了。用 `eval` 的 `innerText` / Markdown 快照 / DOM 几何交叉验证。
- 长页面视觉确认优先用 `fullpage` 截图，再按 DOM 绝对坐标裁剪；不要依赖滚动后的视口截图。
- 读取 `eval` 结果时一律 `JSON.stringify`，避免只看到 `[object Object]`。
- 每次记录 fullpage 图与 CSS 的缩放比例；不同会话/devicePixelRatio 可能不同，不能复用上次的裁剪坐标。
