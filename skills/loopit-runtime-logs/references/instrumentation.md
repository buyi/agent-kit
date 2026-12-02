# 补充关键日志

从业务断点补最少、可关联的事实。先读仓内 docs/skills/runtime_logs.md，用 CodeGraph
定位调用链与既有 logger，按 AGENTS 加载命名、异步生命周期和模块合同。

```ts
import { createLogger } from "@/src/shared/observability/logger";
const logger = createLogger("IM");
logger.warn("message.send.failed", {
  reason: "network_timeout",
  retryCount: retryCount,
  durationMs: elapsedMs,
});
```

变量使用调用点已有事实，不为日志多发请求、同步读盘或遍历大对象。

## 关键位置

- 关键操作开始与唯一终态（成功/失败/取消）、必要的异步交接与状态改变。
- 能区分请求、解析、落库、分发、渲染断点的事实；复用已有 traceId，不新建性能体系。
- error 表示操作终态失败，warn 为可恢复异常，info 为关键状态变化。
  不记录每帧/热循环/完整 payload，不用 error 级别人为触发回传。

## 格式

- namespace：AUTH / NETWORK / FEED / CREATE / IM / STORAGE / APP / NAVIGATION / MEDIA；
  不拼动态用户或 URL，未知模块归 LEGACY。
- 稳定小写点分事件，如 message.send.failed，不插自由正文。
  旧自由文本成为 legacy.message，runtime 不保留原文，不能假设可按它检索。
- 当前字段白名单：reason/code/status/statusCode/retryCount/durationMs/count/size/phase/
  source/traceId/success/state，以及合同中的版本字段。只给布尔、有限数字、短的受约束标识。
  新字段要先改合同和净化逻辑、补行为验证，否则会被丢弃。
- 时间、JS sessionId、sequence、source、level 自动附加，不重复建会话体系。
- 不存消息正文、邮箱、token、Cookie、完整 URL/header、原始 Error/响应对象；
  不访问 getter，不递归未知 payload；local 也不应接收未经约束的秘密材料。

## 入口与稳定性

JS 使用统一 logger。现有 Native Monitor reportMessage/reportError 会额外写稳定 APP
runtime 事件和级别，不保留任意 attrs。普通 native print/OSLog/WebView console 不自动
成为结构化 runtime；需要原生接入时沿现有 adapter，不新开全局 hook 或独立同步写盘器。
业务不得 await 日志写入/上传。拥塞允许丢弃，失败关闭出口；不以日志成功作为业务前提，
不延迟错误弹窗/导航，不改变既有队列、分段、磁盘与超时预算。

## 验证

验证正确事件/终态触发一次、净化后字段仍可诊断、超时/拒绝/重复回调不改变业务结果。
复用测试入口，不只断言源码字符串。执行触达 lint/test、diff check；native 改动再构建。
设备验收上传一个已授权分段，后台按 module/keyword 查到新事件，才称“服务端已收到”。
只有单测或客户端计数时明确验证边界。
