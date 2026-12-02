# DSH start() 返回 ≠ MCP 工具已注册：首个 prompt 看不到工具

## Symptom

DSH 首次真实运行退出 0，但模型最终回答：

> the tool `mcp__qiangge_mobile_ui__mobile_ui_verify_case` is not available in this session. The only tools exposed to me are `bash`, `edit`, `read`, `subagent`, `todo_write`, and `write` — there is no Mobile UI MCP tool to invoke.

Run 结果 `toolCallSummary.total=0`，`verification={imported:false, verified:false, status:null}`。没有报错，也没有 ToolCall；看起来像 Agent 主动不调用，实际是首个 prompt 发出时 MCP 工具还没出现在工具列表里。

## Context

- 2026-10-20，`/Users/buyi/yongyue/qiangge/src/orchestration/dsh-executor.ts`、`src/orchestration/tool-bridge.ts`
- DSH SDK `0.1.0-rc.7`；MCP 客户端 `@deepseek-ai/dsh-mcp-client`
- 能力 server 通过 Cordis 插件 `qiangge-mobile-ui` 以 stdio 启动，模型可见名为 `mcp__qiangge_mobile_ui__mobile_ui_verify_case`
- 失败证据：`evidence/agent-tool-20261020-114028/runs/dsh-android/result.json`，Run `run_099f2b89-7781-4ea2-934e-d6b58edb95b9`

## Root Cause

`DeepSeekHarness.start()` 返回只表示 harness / transport 初始化完成，不保证 `@deepseek-ai/dsh-mcp-client` 已完成 MCP 握手并把工具 schema 发布到 `ctx.tools`。工具注册是异步的，由 `tools/change` 驱动。

原执行器在 `start()` 后立刻调用 `run(prompt)`。DSH 在这一刻看到的工具列表可能还不包含 `mcp__qiangge_mobile_ui__*`，于是模型只能选择内置工具，Run 仍然可以正常退出 0。这是一个静默竞态，不会抛出错误。

## Fix

生成一个独立的 Cordis 就绪插件 `qiangge-tool-ready`，放在 `qiangge-mobile-ui` 之后：

```js
export const inject = ['tools'];

// 监听 ctx.tools.schemas() 和 ctx.on('tools/change')
// 只有看到精确的 mcp__qiangge_mobile_ui__mobile_ui_verify_case 才写 marker
```

marker 使用原子 rename 写入 `<artifactDir>/mobile-ui/tool-ready.json`：

```json
{
  "protocol": "qiangge-dsh-tool-ready/1",
  "ready": true,
  "expectedTool": "mcp__qiangge_mobile_ui__mobile_ui_verify_case",
  "tools": ["mcp__qiangge_mobile_ui__mobile_ui_verify_case"],
  "pid": 12345,
  "at": "2026-10-20T03:47:17.761Z"
}
```

执行器改为先启动、再等 marker、最后才发首个 prompt：

```ts
await activeHarness.start();
await waitForDshToolReady(markerPath, 30_000);
await activeHarness.run(prompt, { onNotification });
```

失败必须闭合，不能盲目继续：

- 超过 30 秒没有 marker：`MOBILE_TOOL_READY_TIMEOUT`
- marker 存在但 `ready=false` 或工具名不匹配：`MOBILE_TOOL_READY_FAILED`
- harness 没有 `start()`：`MOBILE_TOOL_READY_FAILED: ... refusing to race MCP tool registration`

同时写 `mobile_tool_ready` / `mobile_tool_ready_failed` RunEvent，便于区分“工具没注册”和“模型没调用”。

## Verification

- `test/tool-bridge.test.ts` 的 `generated readiness plugin writes the marker only after tool registration` 通过：schema 未注册时 marker 不存在；推送 `mcp__qiangge_mobile_ui__mobile_ui_verify_case` 并触发 `tools/change` 后才出现。
- `test/dsh-sdk.test.ts` 覆盖 readiness 超时，错误匹配 `MOBILE_TOOL_READY|timed out waiting`。
- 最终真实矩阵中，DSH Android `run_68efafef-c022-45ea-aaf3-de3e988cb527` 与 DSH iOS `run_8aa79ff3-22f3-49a4-91e8-11ff8216d3e0` 都有 `mobile_tool_ready` 事件，`mobile_ui.verify_case` ToolCall `succeeded`，RequirementVerification `verified`。
- 全套 130 项测试通过；证据摘要见 `qiangge/evidence/agent-tool-20261020-final/SUMMARY.md`。

## Prevention

1. 永远不要把 `harness.start()` 当作“工具已经可用”；握手对象必须是精确的原生工具名。
2. 没有看到就绪 marker 时 fail closed，不发送首个 prompt。
3. 就绪通知必须由实际的工具注册事件驱动，不能靠固定 `sleep` 猜时间。
4. marker 用临时文件 + rename 原子落盘，并带上期望工具名、工具列表、pid 和时间。
5. 测试要断言“注册前 marker 不存在、注册后才存在”，而不是只断言插件被加载过。

## Keywords

DSH, DeepSeekHarness, dsh-mcp-client, MCP, tool registration, tools/change, readiness marker, MOBILE_TOOL_READY_TIMEOUT, MOBILE_TOOL_READY_FAILED, Cordis, qiangge
