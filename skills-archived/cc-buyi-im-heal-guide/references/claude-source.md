---
name: buyi:im-heal
description: native-im 自愈 loop（交互档 A）。跑 E2E case → 发现问题 → 定根因 → 改 native-im 源码 → 重装复跑，直到绿或止损。改工作区+跑绿即止，diff 给人过目，绝不 commit。触发：native-im 自愈 / im heal / 跑 im case 自己修 / 修到绿。
---

# native-im 自愈 loop（交互档 A）

你（claude/codex）是**大脑**，负责所有判断 + 改 native-im 源码；`~/yongyue/new-mini-agent` 是**确定性执行器（手）**，只跑 case、抓证据。被测代码 = `~/yongyue/leap_loopit_rn/modules/native-im/android`（Kotlin）。

## 先读铁律
开工前**必须**读完整护栏与循环：`~/yongyue/leap_loopit_rn/.e2e/heal-runbook.md`（7 条护栏 + 主循环）。本 skill 只是执行入口，护栏以 runbook 为准。

## 参数
从用户输入提取：
- **case**：要跑/修的 case 路径或名（默认全 `~/yongyue/leap_loopit_rn/.e2e/cases/p0/*.json`）
- **max-loops**：单 case 最多自愈轮数（默认 5）
- **env**：admin 环境 base url（发消息类 case 需要，见下）

## 固定命令
```bash
EXE=~/yongyue/new-mini-agent/e2e.mjs
APP=~/yongyue/leap_loopit_rn
export ADB_PATH="$HOME/Library/Android/sdk/platform-tools/adb"
export PATH="$HOME/Library/Android/sdk/platform-tools:$PATH"

node $EXE doctor --platform android                       # 每轮第 0 步
node $EXE run --case $APP/.e2e/cases/p0/<case>.json --platform android --variant prodDebug
# 发消息类 case 额外需要：
#   export ADMIN_IM_BASE_URL=<设备账号环境的 /api/graphql>   （prod=https://cw1ezp8afn.loopit.me/api/graphql）
#   token 放 ~/yongyue/new-mini-agent/.admin-token（gitignored）
```
证据在 `~/yongyue/new-mini-agent/runs/<runId>/`：run.json（failReason.phase）· logs.ndjson · report.md · screenshots/ · snapshots/ · logcat.log/logcat.app.log。

## 主循环（每个 failing case）
1. `doctor` 环境自检
2. `run <case>` → 读 exit code + runDir
3. **PASS** → 跑全套回归 → 全绿 → 收工
4. `resultKind="blocked"` → 环境/setup 挂了，**不改产品代码**（护栏#1），修环境或升级给人
5. **FAIL** → 收证据（failedStep + logs.ndjson + logcat + snapshot + 相关 native-im 源码，用 codegraph）
6. 证据够定根因吗？不够 → 先给 native-im 加 instrumentation 再复跑，不许硬猜（护栏#2）；够 → 写根因（一句话 + 证据行号）
7. `Edit` 改 native-im 源码
8. **rebuild**：改了 Kotlin → `cd $APP/android && ./gradlew :app:installProdDebug`（热重载不进原生，护栏#3）；只改 JS → Metro reload
9. **diff gate**：`git -C $APP diff` 给用户过目，等确认（护栏#7）；**绝不 commit/push/--no-verify**
10. 复跑此 case（回 2）
- 止损：连续 max-loops 轮无进展 → 停，汇总证据 + 试过的补丁升级给人（护栏#6）

## 判定只信硬信号
只认 `assert_logcat`（logcat `LoopitIM.*` 状态机/ingest 行）+ `assert_db`（im_message/im_conversation/im_outbox 终态），不拿截图像素当证据（护栏#4）。修好一个 case 后跑全套防回归（护栏#5）。

## 记忆
背景与实测锚点见记忆 `project_native_im_heal_loop`（admin GraphQL 契约、XMPP 协议字段、坑）。
