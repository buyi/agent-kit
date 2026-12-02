# codex exec 的 approval_policy=never 会拒绝 MCP 工具：用 server 级 default_tools_approval_mode="approve" 修

## Symptom

Codex 实际发起了 MCP 工具调用，但调用项立刻失败：

```json
{
  "type": "item.completed",
  "item": {
    "type": "mcp_tool_call",
    "server": "qiangge_mobile_ui",
    "tool": "mobile_ui_verify_case",
    "status": "failed",
    "error": {
      "message": "MCP tool call requires approval, but approval policy is never"
    }
  }
}
```

模型随后只能报告 unverified。Run 可能以非零状态结束，也可能出现“进程退出 0 但没有任何验证结果”的假完成。

## Context

- 2026-10-20，`/Users/buyi/yongyue/qiangge/src/orchestration/tool-bridge.ts`
- Codex CLI `0.163.0`，通过 `codex exec` 非交互运行
- MCP server 使用 `-c mcp_servers.qiangge_mobile_ui.*` 注入
- 失败证据：`evidence/agent-tool-20261020-114704/runs/codex-android/result.json`，Run `run_ae053766-49c3-4176-9837-cb52738bcce2`，status `failed`
- 错误原文：`MCP tool call requires approval, but approval policy is never`

## Root Cause

`codex exec` 默认使用 `approval_policy=never`。在这个策略下，需要审批的 MCP 工具调用没有可用的交互审批通道，于是直接被拒绝。工具本身、MCP 握手和参数都没有问题；被拒绝的是审批层。

## Fix

在 MCP server 级别显式允许已配置的工具，不修改全局审批策略，也不使用 `dangerously-bypass`：

```bash
codex exec ... \
  -c 'mcp_servers.qiangge_mobile_ui.default_tools_approval_mode="approve"'
```

代码中由 TOML 安全转义 helper 生成：

```ts
`${prefix}.default_tools_approval_mode=${tomlString('approve')}`
```

该设置只作用于 `qiangge_mobile_ui` 这一个 server，其他工具和全局审批策略不变。

## Verification

- `test/tool-bridge.test.ts` 断言参数中包含 `mcp_servers.qiangge_mobile_ui.default_tools_approval_mode="approve"`。
- 修复后 Codex Android `run_c15e91d5-7d34-4568-af87-8ad371a62ccd` 与 Codex iOS `run_87f59ab9-2422-4b0c-b5b6-d877cae4fc76` 均成功调用 `mcp__qiangge_mobile_ui__mobile_ui_verify_case`，ToolCall `succeeded`，RequirementVerification `verified`。
- 最终矩阵 5 次运行全部 `completed`，4 次成功验证，1 次“退出 0 但未验证”的负路径；未使用 `dangerously-bypass`。证据见 `qiangge/evidence/agent-tool-20261020-final/SUMMARY.md`。

## Prevention

1. 非交互 `codex exec` 场景不要假设 MCP 工具能走交互审批；先看实际 `mcp_tool_call` 结果。
2. 优先使用 server 级 `default_tools_approval_mode="approve"`，不要用全局 `dangerously-bypass` 掩盖问题。
3. 为生成的 Codex 参数写精确测试，防止后续重构把审批配置丢掉。
4. 检查模型日志时区分“工具没注册”“工具被审批拒绝”“模型没调用”；三者都可能导致 `verified=false`，修法完全不同。
5. 记录失败的 `mcp_tool_call` 原始 error，不要只看最终自然语言回答。

## Keywords

Codex CLI, codex exec, approval_policy, never, MCP, mcp_tool_call, default_tools_approval_mode, dangerously-bypass, qiangge
