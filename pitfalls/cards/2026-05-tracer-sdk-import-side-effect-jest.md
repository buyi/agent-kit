# 导入 Tracer SDK 触发 import 期副作用，崩掉单测

## Symptom

新建模块静态 `import { tracer } from "@/src/core/tracer"`，导致**一个原本无关的单测在 import 阶段就崩**：

```
at Tracer.installAppStateGuard (src/core/tracer/core/Tracer.ts:57:14)
at new Tracer (src/core/tracer/core/Tracer.ts:53:10)
at Object.<anonymous> (src/core/tracer/core/Tracer.ts:234:23)  // export const tracer = new Tracer(...)
...
at Object.<anonymous> (.../imageOversizedTrace.ts:19:1)
at Object.<anonymous> (.../SmartCachedImage.tsx:40:1)
at Object.<anonymous> (.../smartCachedImage.test.tsx)
Test Suites: 1 failed | Tests: 0 total
```

## Context

- 仓库：`leap_loopit_rn`。2026-05-29 给 `SmartCachedImage` 加大图上报模块 `imageOversizedTrace.ts`，里面 `import { tracer }`。
- `src/core/tracer/index.ts` 在模块加载时 `export const tracer = new Tracer(...)`，构造函数里 `AppState.addEventListener(...)`。该测试 mock 了 `react-native` 但没提供 `AppState`，于是构造即崩。
- `SmartCachedImage` 被全仓广泛 import，连带把 tracer 拖进每个相关单测。

## Root Cause

`tracer` 是模块级单例，**import 即 `new Tracer()`**（副作用：挂 AppState 监听）。任何静态 import 这条链的文件，在测试 import 阶段就执行构造，测试环境 RN mock 不全 → 崩。`Tests: 0 total`（连 describe 都没跑起来）是 import 期失败的典型特征。

## Fix

惰性 require —— 类型用 `import type`，运行时值在函数内 `require`，让 import 期零副作用：

```ts
import type { Trace, AttributeValue } from "@/src/core/tracer";

function getTracer() {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  return (require("@/src/core/tracer") as typeof import("@/src/core/tracer")).tracer;
}
// 调用处：getTracer().startTrace(...)
```

单测里再 `jest.mock("@/src/.../imageOversizedTrace", () => ({ reportX: (...a)=>mockReportX(...a) }))` 把整模块 mock 掉，彻底不碰真 tracer。

## Verification

- `npx jest <该测试>` 从 `Tests: 0 total`（崩）变成正常通过。
- 确认堆栈里不再出现 `new Tracer` / `installAppStateGuard`。

## Prevention

- 新模块要用「import 即构造单例 + 挂原生监听」的 SDK（tracer / 某些 service）时，默认**惰性 require**，尤其当该模块会被广泛 import 的组件引用时。
- 判据：堆栈顶是 `Object.<anonymous>` 在 import 链上 + `Tests: 0 total` = import 期副作用崩，不是用例逻辑错。

## Keywords

loopit, jest, tracer, import-side-effect, lazy-require, AppState, new Tracer, expo-image, singleton, Tests 0 total
