# Loopit「feature 不黑 / dev 不黑 / 合并才黑」iOS 从游戏详情返回 HomeFeed 黑屏（overlay avoidance request 泄漏 + 合并 scope 错位）

## Symptom

iOS 上，从游戏详情页（`/game/[id]`）**带着评论/@面板**返回 HomeFeed，整屏黑。
强特征：**feature 分支单独跑不黑、dev 分支单独跑不黑，只有两者合并后才黑**（merge-only）。
**只影响 iOS**，Android 不黑。一度误判成跟 `8cdda5052`(adapter 改小写) / `902edfeca`(评论#649) 或 #674 音频
提交相关——全是错方向。

## Context

- `146a61530 feat: NativeFeed弹层缩放动画统一` 引入 `gamePreviewAvoidance` 系统：开半弹层（评论/@）时把背后
  feed 的「游戏区」按 `scale<1 + translateY` 缩起来避让。iOS `NativeFeedView.swift` 真用
  `gameContainer.transform = scaledBy(...)`。
- 链路：`CommentSheetSlot` → `requestOverlayAvoidance({phase})` 写入 `useOverlayAvoidanceStore`（按 `hostScope`
  隔离）→ `useNativeGameAvoidanceTransition(scope)` 读 store → 下发 `gamePreviewAvoidanceActive/scale/translateY`
  props 给 native feed。
- 清理：只有 `requestOverlayAvoidance({phase:"closed"})` 会 `clearRequest(id)`，而它**只在
  `handleCloseAnimationEnd`（关闭动画结束回调）里**被调（`CommentSheetSlot.tsx:560`）。
- 2026-06，feature/homepage_animation_update 合并 dev 期间。

## Root Cause

两层叠加，缺一不黑：

1. **avoidance request 在「宿主屏 pop」路径上漏清**：从游戏详情返回时 SlotInner 走 **unmount**，不跑关闭动画 →
   `emitTransition("closed")` 永不触发 → store 里 `phase:"opening"`、`source:"comment"`、`affectsGamePreview:true`
   的 request **残留**。`CommentSheetSlot.tsx:476-489` 的 unmount 兜底只 `requestDestroy()`，**没清 avoidance**。
2. **merge-only = feature 既有 cleanup 缺口被 merge 条件触发（不是 merge resolution 丢代码）**：
   关键 cleanup 咽喉是 store 的 `emitClosedForScope()`（`src/store/useCommentSheetStore.ts:24`，由 `hide()`/
   `destroy()` 调用）——它**本来就只 emit 旧的 `COMMENT_SHEET_TRANSITION_EVENT`，从来没清新的
   `OverlayAvoidanceStore`**。核验过 `origin/feature/homepage_animation` 与
   `origin/feature/homepage_animation_update`，feature 自带的这个缺口一直在，不是合并把谁的清理代码合没了。
   单边不炸是因为**只凑齐一半条件**；合并后**同时具备**两个条件才炸：
   ① native avoidance 的「长期状态」（feed 被缩放的态会一直保持，直到被显式清）；
   ② 评论/@ 键盘**返回兜底路径**（host pop / 直达 hide，不走关闭动画 → 不发 `closed`）。
   两个条件凑齐 → 触发 feature 原有 cleanup 缺口 → 残留 `comment` avoidance request 被同 scope 的 HomeFeed 读到。
   （`146a61530` 只在 feature 侧、dev 经另一条提交也有同名功能，只是「两边各有一套」让合并恰好凑齐两条件，
   不等于「合并拼出了 scope 错位」。）
3. **只 iOS 黑**：残留的 avoidance props 两端都会下发（Android `NativeFeedPagingView.kt` 也有
   `gamePreviewAvoidanceActive`），但 **iOS 把 `FeedPageCell`/`gameContainer`/`NativeFeedView` 背景显式刷成
   `.black`**（`FeedPageCell.swift:166`、`NativeFeedView.swift:85`、`NativeGameView.swift:160`）→ 游戏区被
   `scale<1` 缩下去让出来的区域全是黑底 → 整屏黑。Android 那几层不是黑底，最多 feed 缩一下，不黑屏。

旁证排除：`8cdda5052`(大小写改名)是另一个 merge-only 雷（feature 大写 `AuthServiceAdapter.ts` vs dev 小写，
case-insensitive 盘合并撞车），但它是**去消雷**的，跟黑屏无关；#674 音频提交、#682 也都无关。

## Fix

**第一刀放在 cleanup 咽喉 `src/store/useCommentSheetStore.ts` 的 `emitClosedForScope()`**——它是 `hide()`/
`destroy()` 的公共出口，把"清旧事件"和"清新 store"收口到一处：

```ts
import { clearOverlayAvoidanceByScopeAndSource } from "@/src/components/overlay/avoidance";

const emitClosedForScope = (scope: string | undefined) => {
  if (!scope) return;
  DeviceEventEmitter.emit(COMMENT_SHEET_TRANSITION_EVENT, { scope, phase: "closed" });
  clearOverlayAvoidanceByScopeAndSource(scope, "comment"); // ← 新增；或 requestOverlayAvoidance({phase:"closed"})
};
```

为什么这是最小且闭环（优于只补 `CommentSheetSlot` unmount cleanup）：

- **hide() 覆盖**：401 / session expired 等**直达 hide**（不卸载组件、不走关闭动画）也清——这正是 unmount 方案漏掉的路径。
- **destroy() 覆盖**：宿主屏 pop 的 unmount 兜底最终 `requestDestroy() → store.destroy() → emitClosedForScope()`，照样清。
- **正常 close 动画**已经会发 `closed`，这里**重复清理是幂等**（store `clearRequest` 对不存在的 id no-op）。
- **不需要** `transitionScopeRef`，也不用动 `app/game/[id].tsx`。

注意定性：这是补 feature **既有 cleanup 缺口**（`emitClosedForScope` 从来没清新 store），不是恢复"合并丢掉的代码"。

## Verification

- 复现矩阵：feature 单独 / dev 单独 → 不黑；合并 → iOS 黑、Android 不黑。命中 merge-only 指纹即可定向到「语义合并冲突」。
- 定位手法：`git log --diff-filter=A -- <gate file>` 找 avoidance 系统由谁引入；`git merge-base --is-ancestor
  <commit> origin/dev` 判断「只在 feature 侧」；`git grep -S 'usePreventRemove|gamePreviewAvoidance' <ref>` 比对两端实现血缘。
- 修复后：返回 HomeFeed 时 `useNativeGameAvoidanceTransition` 读不到残留 → `gamePreviewAvoidanceActive=false`、
  `scale=1` → iOS 不再露黑底。

## Prevention

- **「单分支都没问题、只有合并才出问题」≈ 语义合并冲突**（git 文本自动合并无标记，但组合后语义坏）。别去回滚某个
  「看得见的」单 commit，要看**三方 diff**（feature vs dev vs merged），尤其同一功能**两边独立血缘**时（一边
  146a61530、一边别的提交各实现一套），最容易拼出 emit-scope ≠ read/clear-scope。
- **任何「开浮层→改背后 native transform（缩放/位移/隐藏）」的避让系统，清理要放在「关闭路径的公共咽喉」**：
  别只挂在「关闭动画结束」回调上——还有 host pop（unmount→destroy）、401/session 直达 hide 等**不走动画**的关闭路径。
  把清理收口到 store 的 hide/destroy 公共出口（本例 `emitClosedForScope`），一处覆盖全部，且与正常 close 幂等。
- **改一个状态机时记得把「同一语义的新旧两份状态」一起清**：本例旧 `COMMENT_SHEET_TRANSITION_EVENT` 与新
  `OverlayAvoidanceStore` 表达同一件事（feed 该不该缩放），但 cleanup 只清了旧的——新增并行状态务必在所有清理点同步清。
- **同一现象双端机制可不同**：黑屏只 iOS，是因为 iOS 容器显式 `.black` 背景；底层泄漏是跨端的。别因「Android 没黑」
  就以为 Android 没这个泄漏。
- **case-only 改名（大写↔小写）是经典 merge-only 雷**：在 macOS/iOS case-insensitive 盘上，feature 大写 vs dev
  小写合并会 case 撞车 / Metro haste 命名冲突；但它通常表现为**整包崩**而非某步导航黑屏，别和业务态 bug 混为一谈。
- 排查避让/缩放类「返回黑屏」先看：`overlayAvoidanceStore` 里 request 是否在返回后仍残留（phase≠closed）。

## Keywords

loopit, merge-only, 语义合并冲突, semantic merge conflict, iOS 黑屏, 游戏详情返回黑屏, HomeFeed 黑屏,
overlay avoidance, gamePreviewAvoidance, useOverlayAvoidanceStore, requestOverlayAvoidance,
clearOverlayAvoidanceByScopeAndSource, useNativeGameAvoidanceTransition, CommentSheetSlot, transitionScope,
unmount cleanup 漏清, handleCloseAnimationEnd, 146a61530, NativeFeedView scale transform, FeedPageCell black,
case-only rename, AuthServiceAdapter, 8cdda5052, three-way diff, scope 错位
