# MIUI ProcessSceneCleaner 在 e2e 断言窗口内杀后台 app → 状态机日志「凭空消失」

## Symptoms
- e2e assert_logcat 等待某状态行（如 `to=CONNECTED`）120s 超时，但前段日志显示流程明明快到了
- 目标 tag 的日志在某时刻后彻底静默；稍后同包名出现**新 pid** 重新 `sdk_init`
- 无 FATAL / AndroidRuntime 崩溃痕迹

## Context
- 2026-07-02 深夜，Redmi K40 (MIUI, Android 13)，native-im `im.nav-stress` case
- XMPP 已 `<enabled/>`（登录成功），1.5s 后进程死亡，CONNECTED 永远没打出来

## Root cause
系统侧主动清理，logcat 全局日志里有实锤三连：
```
ProcessSceneCleaner: SwipeUpClean: force-stop pkgName=<pkg>
SmartPower: <pkg>(pid): background->died(365ms) R(process died) adj=250
ActivityManager: Start proc <newpid>:<pkg> for next-top-activity ... caller=com.miui.home
```
诱因组合：case 导航把 app 退到后台（GO_BACK 到栈底）+ 当晚网络慢（XMPP connect 14s，
正常 1.8s）拉长了窗口 + 有人在设备上滑走了任务卡（SwipeUpClean 是用户手势场景名）。

## Fix / Triage
- 判定这类失败 = 环境干扰，**不改产品代码**（blocked ≠ bug）
- 排查口诀：断言超时且 app tag 静默 → 先 grep 全局 logcat `ProcessSceneCleaner|SmartPower|Start proc`，确认进程是否被杀
- case 设计：关键状态断言放在 app 必然前台的阶段；断言前不要留 press_back 到栈底的步骤

## Verification
同 case 23:48 复跑（无人碰设备）PASS。

## Prevention
- MIUI 测试机跑 e2e：电池优化白名单 + 锁后台（任务卡下拉加锁）可减少 SmartPower 干预
- 执行器 pre-flight 可加「screen 交互检测」：run 期间 focus 变化到 launcher/systemui 时给 run.json 记干扰标记

## Keywords
MIUI, ProcessSceneCleaner, SwipeUpClean, SmartPower, background died, adj=250, e2e flake, assert_logcat 超时, 进程被杀, next-top-activity, nav-stress, XMPP CONNECTED
