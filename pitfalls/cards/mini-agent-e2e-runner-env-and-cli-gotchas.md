# mini-agent e2e runner：环境变量与 CLI 四连坑

**日期**：2026-07-18（Loopit picks 轮播 e2e 固化时踩齐）
**环境**：/Users/buyi/yongyue/mini-agent（e2e.mjs），Android 真机 M2104K10AC（serial jrrk8thawg55rkqg，MIUI），macOS，仓库 /Users/buyi/yongyue/leap_loopit_rn

## 症状 → 根因 → 修法

### 1. `run` 报「目标包未安装」但 app 明明装着且在前台跑
- **症状**：`result: 🚧 BLOCKED — 目标包 com.seedleap.loopitapp 未安装在设备上`
- **根因**：`lib/paths.mjs#resolveAdbPath` 依赖 `ADB_PATH` 或 `ANDROID_HOME`/`ANDROID_SDK_ROOT` 或 PATH 里的 `adb`；非交互 shell 三者皆无 → 所有 adb 调用 `r.ok=false` → `isInstalled()` 返回 false → 误判未安装（错误信息完全没提 adb 找不到）。
- **修法**：跑 runner 前置环境变量：
  ```bash
  ADB_PATH="$HOME/Library/Android/sdk/platform-tools/adb" ANDROID_HOME="$HOME/Library/Android/sdk" node e2e.mjs run ...
  ```

### 2. Android 包名传 `--bundle` 无效
- **症状**：`--bundle com.seedleap.loopitapp` 被忽略，runner 按 `--variant`（默认 stagingDebug）映射出 `com.seedleap.loopitapp.test` 再报未安装。
- **根因**：`--bundle` 是 **iOS-only**；Android 显式包名用 `--package`。
- **修法**：`--platform android --serial <serial> --package com.seedleap.loopitapp`。

### 3. `run` 对无 steps 的 MVC case 是浅验证，不是 agentic 探索
- **症状**：MVC case（只有 goal/preconditions/verifications、无 steps）跑 `run` 秒过 PASS，但业务动作（横滑/刷新）根本没发生（loader 把它降级成单条 existence 断言）。
- **根因**：agentic 探索在 `explore` 子命令；`run` 只做确定性回放。PASS ≠ 流程真跑了——验收要看 run 目录 `logs.ndjson` 里关键 step 的 `ok:true` + logcat 硬信号，不能只看 verdict。
- **修法**：要么 `explore "<goal>" --record` 录 steps，要么手写 replay steps 固化进 case；用 `assert_logcat`（`{tags, patterns, notPatterns, order, timeoutMs}`）把日志信号变成机器断言。

### 4. MIUI 真机 keyevent 82 不是 RN dev menu
- **症状**：`adb shell input keyevent 82` 想开 RN dev menu，结果 app 被切到 MIUI 最近任务页。
- **根因**：MIUI 把 MENU 键映射为最近任务。
- **修法**：dev-client 换新 bundle 的可靠路径 = `am force-stop` → `am start` → dev launcher 界面 `uiautomator dump` 找 `http://localhost:8081` 文本节点坐标 → `input tap` 进 bundle。新版 metro 无 `/reload` 端点（404），别指望 curl 重载。

## 附带经验
- 案例式「运营下线数据」类模拟代码**不进源码**：diff 存 `.e2e/patches/*.patch`，配 `apply/revert/status` 幂等脚本做 e2e 前置准备（Loopit 仓库先例：`.e2e/scripts/picks-shrink-sim.sh`）。
- bash 脚本里 `"$VAR（中文括号"` 会把宽字符并进变量名 → unbound variable；紧贴非 ASCII 时写 `${VAR}`。

## 验证
- 带环境变量 + `--package` 后同 case 立即 PASS（run 20260716_142635_-MdKew，72 步/67s，assert_logcat ok:true 641ms）。

**关键词**：mini-agent, e2e.mjs, resolveAdbPath, ADB_PATH, ANDROID_HOME, --package, --bundle, isInstalled 误判, BLOCKED, agentic vs replay, assert_logcat, MIUI keyevent 82, dev launcher reload, expo dev client
