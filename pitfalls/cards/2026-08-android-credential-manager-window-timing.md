# Android Credential Manager 起窗耗时：AppState / ActivityLifecycle 测到的都是透明 shim，不是账号选择器

**日期**：2026-08-25
**项目**：leap_loopit_rn（自研登录栈 / native-google-auth）
**设备**：Redmi M2104K10AC（chopin），Android 13 / MIUI，dev build

## 症状

QA 报「首次安装/首次冷启，点 Google 登录，原生弹窗弹起较慢，且没有 loading」。

## 真实数据（真机 logcat，6 次连续取证）

| # | 领号 preflight（**有**遮罩） | **空窗：撤遮罩 → 账号选择器可见（无任何反馈）** | 其中 GMS `BeginSignInOperation` |
|---|---|---|---|
| 1（相对冷） | 495ms | **1264ms** | 911ms |
| 2 | 645ms | 358ms | 237ms |
| 3 | 628ms | 536ms | 419ms |
| 4 | 547ms | 338ms | 209ms |
| 5 | 633ms | 662ms | 470ms |
| 6 | 454ms | 665ms | 486ms |

点击 → 弹窗可见 = **853ms ~ 1759ms**。前半段（领号）有遮罩，**后半段 338~1264ms 完全没有反馈**，按钮还是禁用的，观感就是"点了没反应"。空窗里的大头是 GMS 自己的 `BeginSignInOperation`，端上加速不了，只能给反馈。

## 根因 / 关键坑

**想给这段空窗加 loading，第一反应是找一个"窗口已呈现"的信号。进程内拿不到这个信号。**

androidx CredentialManager 的真实时间轴：

```
18:25:31.266  端口被调用（遮罩在这一拍撤）
18:25:31.355  START androidx.credentials.playservices.HiddenActivity   ← 透明 shim，用户看不见
18:25:31.440  宿主 onPause（AppState → background）  elapsed=174ms      ← 被透明窗口触发
18:25:31.456  Displayed HiddenActivity: +102ms                          ← 仍然看不见
18:25:31.494  BeginSignInOperation started
18:25:32.405  BeginSignInOperation succeeded                            ← GMS 算了 911ms
18:25:32.407  START com.google.android.gms/...AssistedSignInActivity    ← 真正的账号选择器
18:25:32.528  焦点 → AssistedSignInActivity                             ← 用户这一刻才看见
```

两个候选信号**都测的是透明 shim**，差一个数量级：

| 候选 | 测出来 | 真值 | 为什么错 |
|---|---|---|---|
| `AppState` 离开 active | 54–174ms | 338–1264ms | 宿主 onPause 是被**透明** `HiddenActivity` 触发的 |
| `CredentialWindowWatcher.sawAnyWindow`（进程内 `ActivityLifecycleCallbacks`） | 同上 | 同上 | 它记的同样是 `HiddenActivity`；该文件注释自己就写着「GMS 的账号选择界面跑在 `com.google.android.gms` 进程里，本回调看不到它」 |

**账号选择器跑在 GMS 进程，进程内的 `ActivityLifecycleCallbacks` 结构上看不到它。**

## 正确做法

**别找信号，改判据**。因为账号选择器是 GMS 进程的**独立全屏 Activity**：

1. 它盖上来之后宿主完全不可见 ⟹ 遮罩留在它下面**用户根本看不到**；
2. 弹窗关闭 → 宿主重获焦点 → 取证 settle 只差 **13/13/14/14/24/24 ms**（6 次实测）⟹ 遮罩紧跟着撤，不会出现"回到 App 还在空转"。

所以直接让遮罩覆盖整个 `collecting` 即可（把 `collecting` 纳入 busy 判据），不需要任何"窗口已呈现"信号。

⚠️ **iOS/Apple 未验证**：`ASAuthorizationController` 若是半屏 sheet 而非全屏 modal，遮罩会露出来，需单独真机确认。

## 量测方法（可复用）

JS 侧打一条"端口被调用"的日志（带时间戳），其余全部从系统 logcat 取，两者时间戳同轴：

```bash
adb logcat -d | grep -E "ActivityTaskManager: START|Displayed|Input focus has changed|Auth.Api.Credentials"
```
关键锚点：`START ...HiddenActivity` → `BeginSignInOperation started/succeeded` → `START ...AssistedSignInActivity` → `Input focus has changed to ...AssistedSignInActivity`（**最后这条才是用户看见的时刻**）。

## 临时 instrumentation 的两个反面教训

那段 probe 后来被删掉了，原因值得记：

1. **它在目标场景里产出 0 行**。日志走 `log()` → dev 才进 console；release 只走 `SupportDiagnosticsService` → `fullTraceGate` 按**身份**评估，而目标场景是「首次安装 + 登录前」，结构上没有身份 ⟹ 闸门必关。**加日志前先确认它在目标场景的出口是通的。**
2. **它能自造假阴性**。只订阅 `AppState` 的 `change`、**从不读起始的 `currentState`**：宿主本来就不在前台时，"没收到 change" 会和"窗口压根没起来"完全同形。而这一格被写成了判据（"线上一条都不出现就说明信号不成立"）⟹ 它能凭自己的缺陷否掉一条本来正确的修法。

## 关键词

Android, Credential Manager, HiddenActivity, AssistedSignInActivity, GMS, BeginSignInOperation, Google 登录, 弹窗慢, 没有 loading, AppState, ActivityLifecycleCallbacks, 起窗耗时, 透明 Activity, logcat 时间轴, instrumentation 假阴性
