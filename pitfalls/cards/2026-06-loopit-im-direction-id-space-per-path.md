# Native IM 己端/对端判定：按 id 空间分字段（历史=accountUserId，实时=imUserId），别"统一用 imUserId"

**项目**：loopit (leap_loopit_rn) · `modules/native-im/android`
**日期**：2026-06-30

## 症状 / 触发

- 看 `MessageDirectionResolver` 调用方时直觉冒出："历史和实时算方向，self 侧不应该都用 `imUserId` 吗？为啥历史用 `accountUserId`？" → 想"统一成 imUserId"。
- 历史踩坑（RD-914）：同机切号 / carbons 场景**气泡方向翻转**（自己发的跑到左边、对端跑到右边），头像跟着取错。

## 上下文

`IMIdentity`（`domain/IMIdentity.kt`）有**两个独立、类型禁止互换**的 id：
- `accountUserId`（**业务 id** 空间）
- `imUserId`（**XMPP JID localpart** 空间）

三条产生消息的路径，sender 来自不同空间：
- **实时收信**：sender = XMPP `stanza.from` 的 localpart（`XmppMessageMapper.kt:102-104`）→ 配 `imUserId`（`IncomingMessagePump.kt:219`，provider 在 `IMClientImpl.kt:153` 接 `myImIdOrNull()`）。
- **历史**：sender = REST API 的 `senderUserId`（业务 id，`IMBackendJson.kt:207`）→ 配 `accountUserId`（`ConversationService.kt:222` → `ConversationDtoMappers.kt:71`）。
- **出站（实时发）**：硬编码 `OUTGOING`，不比对。

## 根因

**direction 判定必须在"同一个 id 空间"内比对。** sender 在哪个空间，self 就取同空间字段：
- 历史 sender 是业务 id → 必须比 `accountUserId`（业务 id）。
- 实时 sender 是 localpart → 必须比 `imUserId`（localpart）。

"统一用 imUserId"会让历史变成"业务 id 的 sender vs localpart 的 self"——**跨空间比对**，这正是 RD-914 翻转的根因。`MessageDirectionResolver` 注释明令禁止各处自写 `senderId == accountUserId`，统一走它（① wire direction 优先 → ② `normalize()` 剥 `u_`/`@domain`/小写后比 → ③ 默认 INCOMING）。

## 为什么"看起来用哪个都行"（陷阱诱因）

当前部署 **XMPP 用户名直接用业务 id**，即 `imUserId == accountUserId`（取值相同）。真机 hash 实锤（`IMLog.acct(id)=Integer.toHexString(id.hashCode())`，hash 前不归一）：

```
1997891316347842560 → acct#1ab83561  （历史 account 与实时 selfId 同值 = 我）
2070195764809695232 → acct#43243e01  （历史 senderId 与实时 senderId 同值 = 对端）
```

两个空间取值恰好相同，所以混用"暂时也不翻"——**但这是巧合/构造保证，不能依赖**。后端哪天把 XMPP 用户名改成 `u_<业务id>`，正确写法（各用各字段 + normalize 剥 u_）仍稳；混用就会塌。

## 正确做法 / 修法

- **保持各路径用各自空间的 self 字段**：历史 `accountUserId`、实时 `imUserId`。不要"统一"。
- 一切方向判定走 `MessageDirectionResolver`，禁止散写 `senderId == accountUserId`。
- 写时在各自空间判定一次落 `im_message.direction` 列；读路径只读列、不重算；UI 只看 `message.direction`。

## 验证

- dev 包（verbose=on）抓 `dirdbg_realtime`（tag `LoopitIM.Message`）/ `dirdbg_history`（tag `LoopitIM.Backend`）：字段 `senderId` / `account`(历史) / `selfId`(实时) / `resolved`。
- carbons：自己另一台发的消息，实时 `senderId(=自己localpart) == selfId(imUserId)` → `OUTGOING`，右侧。
- 同一条我发的消息：实时发恒 OUTGOING、历史重载 `senderId==account` 也 OUTGOING（一致）。

## 预防

- code review 看到"想把 direction 的 self 侧统一成一个 id"时，先问"两个 sender 各在哪个空间"。
- 后端历史**当前不下发 `direction`**（`wireDirection` 日志 0 行，全靠 senderId 比对）；后端真上 `direction` 字段时**回归**方向一致性。

## keywords

native-im, MessageDirectionResolver, direction 翻转, RD-914, 己端 对端, imUserId, accountUserId, XMPP localpart, 业务 id, id 空间, carbons, 气泡方向, dirdbg, IMLog.acct, normalize, senderUserId
