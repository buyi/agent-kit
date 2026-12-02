# mobile-ui-runtime 的 close() 接收裸 sessionId，不是 { session_id } 请求体

## Symptom

适配器按 JSON-RPC 请求体形状调用关闭：

```js
runtime.close({ session_id: opened.session_id }, signal)
```

而库方法签名是 `close(sessionId: string, signal?: AbortSignal)`。调用契约不匹配：关闭参数不是 RPC request 对象，session 标识不会按预期传入。

## Context

- 2026-10-19，`/Users/buyi/yongyue/qiangge/src/mobile-runtime.ts`
- `mobile-ui-runtime` provider `agent-device` 版本 `0.21.1`，协议 `mobile-ui/1`
- 同一适配器的 `open` / `snapshot` 确实接收请求对象，容易误以为 `close` 也一样。

## Root Cause

`mobile-ui/1` 协议里的 `open`、`snapshot` 是 request 对象，字段为 `session_id`；但 `MobileUiRuntime` 的 `close` 是客户端方法，第一参数直接是已打开会话的字符串 ID。把协议请求形状套到客户端方法上，参数身份错位。

## Fix

```ts
const closed = await runtime.close(opened.session_id, closeSignal);
```

测试里对 fake runtime 的参数身份做精确断言：

```ts
assert.equal(fake.calls.close[0]!.sessionId, 'session-mobile');
```

## Verification

- `test/mobile-runtime.test.ts` 4 项通过，close 收到字符串 `session-mobile`
- 真实 Android `session 0e043152-8bac-4101-9e5d-71fb53be3c7e`、iOS `session c2df79c1-8bf8-416b-91ba-ad63837db315` 均关闭成功，`device.cleanup` 为 `passed`
- Run：Android `run_6be7904b-3800-49b8-a850-ed217e44182b`、iOS `run_6f554c22-b468-43a7-bd6a-1d1c390b917d`，均 `completed`，副作用 `confirmed`

## Prevention

1. 接入 SDK 前先读 `lib/index.d.ts` 或方法签名，逐方法确认参数是 request 对象还是裸值。
2. 不要根据同组其他方法推断签名：`open(request, signal)` 与 `close(sessionId, signal)` 可以并存。
3. fake runtime 断言参数身份（字符串 vs 对象），而不只断言「close 被调用过」。

## Keywords

mobile-ui-runtime, MobileUiRuntime, close, session_id, sessionId, agent-device, JSON-RPC, 参数形状, TypeScript, qiangge
