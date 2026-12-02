# OverlayProvider 挂在 router 之上：浮层跨路由残留（幽灵弹层），且 CR 给的修法是死代码

- 日期：2026-07-14
- 项目：leap_loopit_rn（分支 feature/report-refactor）
- 设备：小米 M2104K10AC (chopin)，Android，dev build + Metro
- 关键词：OverlayProvider, expo-router, 浮层, overlay, 幽灵弹层, 举报弹层, report-modal,
  share-overlay, 跨路由残留, CR 误诊, 对照实验, deeplink 复现

## 症状

举报弹层（`report-modal`）开着时，发生一次**不经手指触碰弹层**的导航（点推送通知 / deeplink /
会话过期跳转），弹层会**跟着浮到新页面上**。真机复现：首页开举报弹层 → `adb` 打
`leaprn://blocked-accounts` → 弹层浮在「Blocked Accounts」设置页上，且仍锁着离开前那个作品的 id，
在设置页上点分类还能继续举报那个作品。

## Code Review 是怎么误诊的

CR 结论：

> 宿主（Home/Game/Profile/Tag）的统一清理只关 share-overlay / remix-overlay / screenshot-share，
> 没有关 report-modal。补 `hideOverlay("report-modal")` 即可。

**这个诊断和修法都是错的。** 两条实锤：

1. **那几个 `closeXxxOverlays()` 在这条路径上根本不会被调用。** Home 是 tab，deeplink 只是往上
   push 一个路由，**Home 不卸载**，unmount cleanup 不触发；弹层开着时 feed 划不动（滑动会被弹层
   自己的手势吃掉，真机验证 pos 不变），所以「切 feed 翻页」这个触发点也够不着；hashtag/mention
   点击同理点不到。→ **加那行 `hideOverlay` 是死代码，永远不执行。**

2. **对照实验：分享面板（`share-overlay`）一模一样地漏。** 同样操作，Share 面板也浮在 Blocked
   Accounts 上。`share-overlay` 在 dev 上早就存在 → **这不是举报功能引入的回归，是 OverlayProvider
   的老病。**

## 根因

`src/components/overlay/OverlayProvider.tsx`：

- 它挂在 `app/_layout.tsx` 的 **router 之上**，且对路由**零感知**（无 `usePathname` /
  `useSegments` / 导航监听）。后 push 的路由渲染在浮层**下面** → z 序倒置。
- `overlays` 数组同时承担**两个语义**：「注册表」（这个浮层逻辑上开着）和「渲染列表」（它正显示在
  屏幕上）。于是只能表达两种状态：

  | 需要的状态 | 数组能表达吗 |
  |---|---|
  | 不存在 | ✅ 不在数组里 |
  | 存在且可见 | ✅ 在数组里 |
  | **存在但被别的路由盖住，暂时不该显示** | ❌ **无法表达** |

第三种状态无处安放，这就是全部的病根。两个直接后果：

- **CR 的方向必然错**：想让浮层从屏幕消失，唯一工具是 `hideOverlay` = 从数组删除 = **销毁**。
  用户正在填举报，跳走再回来发现举报框没了——你能做的只有「关掉」，做不到「藏起来」。
- **`useReportModalController` 的 `hiddenReason` 是被逼出来的**：provider 给不了「隐藏但活着」，
  controller 只能在组件内部自己造一个（`hiddenReason` + `guidelinesVisitedRef` +
  `suppressCloseSettledRef` + pathname 监听 effect + `InteractionManager` 等动画）。这一整套是在
  补 provider 缺的那一块，而且只是一份**白名单**——只认 `/report-evidence` 和 `/guidelines`
  两条它接线过的跳转，白名单之外的导航一个都不认。

## 修法（设计已定，未实施）

默认**关闭**，不是默认恢复。浮层显式声明自己流程包含哪些路由：

```ts
showOverlay("report-modal", <PostReportModal/>, {
  ownedRoutes: ["/report-evidence", "/guidelines"],  // 这两个路由是本流程的一部分
});
```

provider 规则三行：

| 当前 pathname | 行为 |
|---|---|
| `=== ownerRoute` | 渲染 |
| `∈ ownedRoutes` | 留在注册表，不渲染（藏） |
| 其他任何路由 | **关闭**（从注册表移除） |

「藏」的状态因此是**有界的**——只在声明过的路由上存在，不会有僵尸条目 / 内存泄漏 / 十分钟后诡异复活。
其余 6 个浮层零配置，默认离开即关。`hiddenReason` 整套可删。

详见设计文档：`~/yongyue/newer/doc/loopit-overlay-provider-route-scoping.md`

## 三个必须盯的点（否则引入新 bug）

1. **`contextValue` 引用稳定性（有前科）**：OverlayProvider.tsx 106–110 行的血泪注释——往 context
   value 里塞反应式字段，会让下游大量 `useEffect(..., [overlay])` 的 cleanup 链触发，**把刚 push
   的浮层立刻 hide 掉**（share/remix/screenshot「瞬闪」regression）。加 `usePathname` 只让 Provider
   自身重渲染，`showOverlay` 必须靠 `pathnameRef` 读路由、deps 保持 `[]`，绝不能写成
   `useCallback(..., [pathname])`。**这条要用测试锁死。**
2. **`pathnameRef.current = pathname` 放在 render 里，不要放 useEffect**：否则某个页面在自己 mount
   的 effect 里调 `showOverlay` 时，ref 里还是**上一个路由**，浮层一创建就被判为「不属于当前路由」。
3. **`hasOverlay()` / `useOverlayPresenceStore` 的 count 口径必须改成「当前可见数」**：
   `screenshotShareGuard` 靠它判断有无浮层。若仍统计注册数，一个隐藏中的浮层会让 count > 0 →
   **你人已经在别的页面，截图分享却一直被误抑制。**

## 排查方法论（本卡最值得复用的部分）

1. **构造「绕过手指」的导航**：真机上用 `adb shell am start -a android.intent.action.VIEW -d
   "leaprn://<route>" <pkg>` 即可，不用等真推送。这类「非触摸导航」是浮层/弹层类 bug 的标准触发器。
2. **验证真实用户够得着**：`adb shell cmd statusbar expand-notifications` → 截图确认系统通知栏
   **画在 RN 浮层之上** → 证明用户能在弹层开着时点推送。合成触发 ≠ 可达路径，必须补这一步。
3. **做对照实验再定责**：怀疑「新功能引入的回归」时，用**同类旧功能**跑同一条路径。分享面板一漏，
   立刻证明这是老病、不是本分支的锅——直接推翻了 CR 的整个归因。
4. **别信 CR 的因果链，去看那个函数会不会被调用**：CR 说「宿主清理漏了 X」，先查清理函数的**调用点**
   在这条路径上是否触发。本例中三个触发点全部够不着 → 修法是死代码。

## 关联

- 反例教训：`cards/2026-07-import-list-not-call-evidence.md`（找到文件 ≠ 调用证据；本卡是同一类
  错误的 CR 版本：**清单里缺一项 ≠ 补上那一项就能修好**，得先证明那段代码会被执行）
- 真机验证纪律：feedback「跨页同步 bug 必须实地验证再定级」——本例中我先前推断「避让状态会残留、
  webview 卡压缩态」，**真机打脸**（避让在每条关闭路径上都自愈），已撤回。注释/推断 ≠ 真机。
