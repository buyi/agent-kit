# qiangge Agent 工具桥

## Context

- 仓库：`/Users/buyi/yongyue/qiangge`
- 架构：严格四层 `access → orchestration → capability → infrastructure`，跨层只允许通过目标层 `index.ts`
- 运行器：Codex CLI `0.163.0`、DSH SDK `0.1.0-rc.7`
- 移动能力：`mobile-ui-runtime` provider `agent-device` `0.21.1`
- 模型可见工具：`mcp__qiangge_mobile_ui__<raw>`，验证入口为 `mcp__qiangge_mobile_ui__mobile_ui_verify_case`

## Pitfall Cards

- [DSH start() 返回 ≠ MCP 工具已注册：首个 prompt 看不到工具](../cards/2026-10-dsh-mcp-tool-registration-race.md)
- [codex exec 的 approval_policy=never 会拒绝 MCP 工具](../cards/2026-10-codex-mcp-approval-never.md)
- [mobile-ui-runtime 的 close() 接收裸 sessionId，不是 { session_id } 请求体](../cards/2026-10-mobile-ui-runtime-close-session-id-signature.md)

## Invariants

- Agent 退出 0 不等于业务验证通过；Run 状态与 RequirementVerification 状态分离。
- DSH 必须先看到 `qiangge-dsh-tool-ready/1` marker，才能发送首个 prompt。
- Codex 使用 server 级 `default_tools_approval_mode="approve"`，不使用 `dangerously-bypass`。
- 能力工具调用记录为 Run/Attempt 下的 ToolCall，不创建子 Run。
- 每次真实运行写完整 `model-io/<runId>.jsonl`，不截断，不记录环境变量值或凭据。

## Final Evidence

`evidence/agent-tool-20261020-final/SUMMARY.md`：

- DSH + Android、Codex + Android、DSH + iOS、Codex + iOS 四次真实 `mobile_ui.verify_case` 均 `verified`
- 一次 Codex 退出 0 但未调用工具，确认 `verification.imported=false`
- 5/5 条 model-io 的 SHA-256、字节数和记录数一致
- 130 项测试、typecheck、build、OpenSpec strict validation 通过

## Keywords

qiangge, Codex CLI, DSH, MCP, mobile-ui-runtime, agent-device, four layers, ToolCall, model-io
