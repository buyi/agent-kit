# Playbook: 定位「莫名跳转 / 误触发导航」的来源（免 adb 屏幕浮层探针）

## When To Use

RN + expo-router app 出现「点某处莫名其妙跳到了不相干的页面」类 bug，且满足任一：

- 复现者是**非开发用户 / QA**，手机没开发者模式、不会 adb logcat。
- 现象**间歇、点哪都可能触发**、落点还会变（如"之前跳搜索页、这次跳通知页"）。
- 怀疑是 WebView / feed / overlay 的点击被错误路由，但静态看代码定位不收敛。

典型案例：Loopit feed 里玩 H5 游戏，点游戏内控件却莫名跳到「消息通知页 / 搜索页」。

## Procedure

### 1. 先穷举导航来源 + 几何排除（静态收敛，别急着加探针）

```bash
# 落点页面的所有 router.push 调用点（UI 入口通常就 1-2 个）
grep -rn "push(\"/notifications\")\|push('/notifications')\|push(\"/search\")" src app --include="*.ts" --include="*.tsx"
```

- 把落点路由的**全部程序化入口**列出来（UI onPress、deeplink、coordinator）。
- 几何排除：若怀疑是「点击穿透到顶部 icon」，先确认布局——例如 native-feed 把 WebView **插在 header 下方**（`PageItemView.kt` `top = headerHeightPx`），游戏内容根本碰不到右上角 icon ⇒ 误跳只能是**程序化 router.push**，而非命中区穿透。
- 结论：落点只能来自「那几个 push 调用点之一」，问题收敛成"复现时到底哪个 push 被调了 + 调用栈"。

### 2. 装屏幕浮层导航探针（patch expo-router）

新建临时模块（**不 gate `__DEV__`**，否则 release 包里被剥掉）：

- patch `router.push / navigate / replace`：包装原方法，命中可疑落点路径时弹一个**可滚动 + 可选中 + 长按/按钮复制**的 RN `<Modal>` 浮层，显示「目标路径 + `new Error().stack`」。
- 同时 `console.log` 全量（Metro 终端可见、可读、不截断）。
- 用 `expo-clipboard` 的 `Clipboard.setStringAsync` 做"复制堆栈"按钮。
- 挂到根布局 `app/_layout.tsx`（side-effect import 触发 patch + 挂 `<Overlay/>`）。

关键实现点（避坑见同名 card）：
- **别用原生 `Alert.alert` 显示长栈**：iOS Alert 长文本会截断。用自定义 Modal + ScrollView + selectable Text。
- 浮层只对**可疑落点**弹窗（避免正常导航刷屏），但 console 打全量。

### 3. 复现取栈

- **开发自己**：Metro 跑（`r` reload），复现 → 栈可读（带文件名:行号）→ 复制 Metro 终端 `[NAV-PROBE]` 段。
- **给非开发用户**：打 release APK（`npm run build:androidRelease` → `assembleProdRelease`）发用户 → 用户复现 → 点"复制堆栈"按钮发回。⚠️ release 栈是压缩乱码，只用于"复现确认"，可读栈仍靠 Metro（见 card）。
- 复现时**别主动点真 icon**（那是合法跳转、也会弹窗）；要的是"我没点却跳了"那一次的栈。

### 4. 读栈定位 + 删探针

- 栈第一帧（同步调用者）≈ 真凶文件:行。
- 若栈在异步边界断开（setTimeout / 事件总线 / 手势回调 / native→JS 回调），需在该边界再加一层探针。
- 定位后**删干净**：探针模块 + `_layout.tsx` 的 import 和挂载点。诊断代码不进修复 commit。

## Verification

- Metro 终端出现 `[NAV-PROBE] installed`，且复现时打印 `[NAV-PROBE] push → /xxx` + 栈。
- 浮层能弹出、能复制、iOS 不截断。
- `npx tsc --noEmit` 对探针文件无类型错误。

## Notes

- 这是**纯诊断 instrumentation**，不是修复；遵循 systematic-debugging 的 Iron Law：根因没锁死前不提/不写修复方案。
- 关联：踩坑库 card `2026-06-loopit-misrouted-nav-onscreen-probe.md`（具体坑：iOS Alert 截断 / release 栈乱码 / `| tail` 缓冲）。
- 同类思路可推广：任何"想知道某全局函数被谁调了"的场景，都能用"patch + `new Error().stack` + 屏幕/日志输出"抓现行。
