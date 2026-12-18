---
name: giddy-android-loop
description: 用于 Giddy apps/mobile2 的 Android 故障复现、修复验证和回归，例如“排查 Chat 重进”“看看 P-02 为什么失败”“验证这个 Android 修复”。也适用于功能编号和 runId 诊断。纯设计同步、UI 沙盒编辑、iOS 和服务端任务除外。
---

# Giddy Android 修复与验收

确认当前仓库有 `apps/mobile2/bin/giddy` 和 `apps/mobile2/android`。先用一句话说明用户可观察的预期。遵循仓库和 `apps/mobile2/AGENTS.md` 的范围与 S/M/L 约定。只读任务止于诊断。技能被选中不代表已授权安装、写入、计费或发布。

## 选择检查

以下命令在 `apps/mobile2` 运行。已有运行编号时优先诊断原记录，尤其是发送、回溯、重置和可能计费的操作。并行任务用确切的 `runId`，避免 `latest` 指向别人的运行。

- `./bin/giddy verify --list` 提供部分目录。按需查看 `contracts/features/biz.features.json`、`contracts/features/infra.features.json` 或 `tools/ai-tester-scenarios/prime-paths/`。读实际步骤和断言，选能证明目标的最小检查。只查询动作列表和消息 ID 能证明探针可用，无法证明回溯完成。
- CLI 与 Runtime MCP 任选一个执行写操作。核对请求受理、业务完成和独立回读各自的证据。禁止为比较两个入口而重复写入。
- 同步设计时优先使用可用的 `giddy-ui-loop`。纯 UI 沙盒按仓库根目录的 `apps/mobile2/skills/giddy-ui-forge/SKILL.md` 执行。UI 交付需要设计基准和设备渲染对照，保留语义锚点。

## 运行前提

需要设备时，确认测试环境、分配给本任务的 `DEVICE`、已安装构建及其对应的提交与本地改动。记录场景版本、测试数据和目标对象。多台设备时显式选择，不抢用其他任务的设备。

场景要求登录时，用 `./bin/giddy device --platform android --device "$DEVICE" --cmd auth.inspect` 检查状态，只记录是否满足要求。真实服务端验收使用测试环境认可的身份。`auth.mock_login` 会替换当前本地账号，仅用于授权的可丢弃模拟环境。账号不符、数据缺失或目标不唯一时，在业务操作前停止，说明如何恢复。

## 执行与诊断

将 `TARGET` 设为功能编号、主路径或场景文件。先检查场景副作用与任务授权。设备场景执行 `./bin/giddy verify "$TARGET" --device "$DEVICE"`，保留返回的运行编号。

用 `./bin/giddy diagnose "$RUN_ID"` 查最早偏差。按需追加 `--section steps`、`--section http` 或 `--section biz`。诊断自身成功只说明查询成功，原结果看 `runOutcome`。详情为空时核对 `build/giddy-runs/<runId>/report.json` 中的步骤、套件结果和诊断目录。

| 观察 | 下一步 |
|---|---|
| 环境受阻、能力缺失、工具或采集出错 | 保留原始状态，报告缺少的前提和下一步。不能据此判定业务故障。 |
| 动作已派发，缺少本次操作的独立证据 | 标为待核实。只读核对会话、操作及新增消息，禁止盲目重发。 |
| 证据完整，目标断言失败 | 用 CodeGraph 定位首个偏差。获准修复后先写最小失败回归，再修根因。 |
| 工具返回通过 | 确认目标断言执行过，证据属于本次操作，清理成功。只报告实际证明的范围。 |

## 复验与留存

在修复构建上复跑同一场景、同一断言和等价的隔离数据。需要写入时用新的可丢弃样本。清理本次引入的测试状态与故障注入，清理失败单列。

以 `P-02` 为例，先确认已登录且能识别同一会话。过缓存窗口重进后，在本次请求序号之后核对该会话的详情同步恰好一次。若脚本只选首行和统计路径，补核对会话归属。登录弹窗挡住入口时，先处理登录前提。

报告预期、实际、脱敏证据编号、修复前后同一断言的结果、清理状态及尚未证明的部分。回归优先复用原场景或单测。禁止附带聊天原文、凭据和原始设备标识。
