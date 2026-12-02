# RN 承载的 Android 原生 View：detach ≠ 销毁，onDetachedFromWindow 里禁止做清理（黑屏/头像全灭，同坑两踩）

## Symptom

同一根因两次不同表象（Loopit native-im，2026-06 末 ~ 2026-07-02）：

1. **返回黑屏**：`NativeIMConversationView`（挂 RN 路由的 ExpoView）从 `/webview`、`/user/[id]` 返回后整页黑屏——曾在 `onDetachedFromWindow` 里 teardown fragment + cancel CoroutineScope，scope 死透后 reattach 的 mount 全废。
2. **会话列表头像全灭**：列表/消息气泡头像全部退化为 fallback 首字母（V 标、文字正常，只有图没了）。`IMAvatarView` 曾在 `onDetachedFromWindow` 里 `clear()`（取消 Glide 请求 + imageView 置 GONE）。Room 库 `im_conversation.avatarUrl` 实测完好（adb run-as 拉库 sqlite3 验证）→ 纯渲染层回归。

## Context

- Loopit RN (Expo) + `modules/native-im` Android 原生页；原生 View/Fragment 经 ExpoView 挂进 expo-router 导航栈。
- react-native-screens 把**后台屏整棵 detach 是常态**：push 任何路由上去，下层 screen 的原生 view 树全部 `onDetachedFromWindow`；返回时 **reattach 同一实例，不会有人重新 bind/mount**。
- RecyclerView 自身的回收/复用也常态触发 detach。
- 涉及文件：`bridge/NativeIMConversationView.kt`、`bridge/NativeIMConversationListView.kt`、`ui/common/IMAvatarView.kt`。

## Root Cause

把 `onDetachedFromWindow` 当成「view 永久离屏/销毁」信号。在 RN 承载环境这个假设不成立：detach 是导航常态，且 **re-attach 后没有任何机制重新 bind**（RecyclerView 只在数据变化/回收复用时 rebind；ExpoView 的 props 不会重发）。于是 detach 里做的任何清理（cancel scope、remove fragment、Glide clear）都成为不可恢复的破坏。

## Fix

- 黑屏（先踩）：detach 只清 pending 布局回调；真正销毁走 Expo 模块 `OnViewDestroys → view.destroy()`（RN 确认 drop view 才拆）。
- 头像（后踩，2026-07-02）：删掉 `IMAvatarView.onDetachedFromWindow` 的 `clear()`。释放归还既有正确挂点：`Adapter.onViewRecycled` / `holder.recycle()`；退出转场防闪由「AVATAR scene 走 application context 加载」独立承担（Glide 不再随 Fragment 生命周期自动清）。

## Verification

- 单测反断言防回归：`IMAvatarViewTest.onDetachedFromWindow_mustNotClearAvatar`（detach 后 loader.clears 不增）+ `explicitClear_releasesAvatar`。
- 真机：列表 → 进会话 → 返回，头像保持真图；进出会话 header 无闪残留（Bug2 不回归）。
- 数据侧排除法：`adb shell run-as com.seedleap.loopitapp cat databases/loopit_im_*.db` 拉到本机 sqlite3 查 `im_conversation.avatarUrl`——URL 全在 → 锁定渲染层。

## Prevention

- **RN 承载的 Android 原生 view，`onDetachedFromWindow` 里只允许清"帧回调/监听"这类幂等可重建的东西；禁止 teardown fragment、cancel scope、clear 图片、置 GONE。**
- 销毁时机三选：Expo `OnViewDestroys`（RN drop view）/ `Adapter.onViewRecycled`（列表回收）/ Fragment `onDestroyView`（页面真销毁）。
- review 关键词：任何 PR 里出现 `override fun onDetachedFromWindow` 先问一句「re-attach 后谁负责恢复?」——答不上来就是坑。
- 同理审视 iOS `didMoveToWindow(nil)` / `willMove(toWindow:)`。

## Keywords

onDetachedFromWindow, detach is not destroy, react-native-screens, ExpoView, RN 承载, RecyclerView recycle, Glide clear, 头像 fallback, 返回黑屏, OnViewDestroys, onViewRecycled, native-im, IMAvatarView, NativeIMConversationView
