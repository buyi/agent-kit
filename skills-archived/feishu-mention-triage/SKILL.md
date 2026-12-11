---
name: feishu-mention-triage
description: >-
  监听并研判飞书群里直接 @我 的消息，自动拉取群聊/线程上下文，并按问题类型联动三项只读核查能力（Sentry 指标与日志、ThinkingData 指标 SQL、GitHub 跨仓代码与 PR/分支），输出结构化结论与可直接回复的草稿（默认绝不自动发送，仅在用户明确说“代发/发出去”后回复）。适用于用户说“监听 @我的消息”、“开启 @我 值守”、“查一下最近 @我的消息”、“帮我回一下刚才那个 @我”或贴入飞书群聊问题需要多源取证起草回复时。
---

# 飞书 @我 消息监听、三源核查与回复起草

本技能复用本机 `mentionbot` / `crbot` 共享飞书 OAuth 令牌与刷新锁，提供**对话内后台监听 + 按需回查 + 三源只读核查 + 人工确认代发**闭环。

## 核心铁律（必须严格遵守）

1. **仅响应直接 `@我`**：默认严格过滤纯 `@所有人`（`isAtMe === true`）、自己发的消息和已撤回消息，除非用户显式要求查看 `@所有人`。
2. **默认只读，绝不自动群发**：任何核查只执行只读查询（Sentry / TD / GitHub / 本地 `git show`），绝不修改代码、绝不切分支、绝不自动往飞书群发消息；每次只输出回复草稿并标注「如需代发请说」，**只有在用户明确回复“代发 / 帮我发 / 发出去”后**，才允许带 `--confirm` 调用 `reply` 命令。
3. **不臆测、标清证据来源与边界**：每条结论必须注明来自代码（具体仓库/分支/文件/符号）、TD（具体时间窗/环境/事件口径）还是 Sentry（具体环境/版本/数据集）；未核实或受限于环境/后端的部分明确标出。
4. **凭证与隐私脱敏**：严禁打印或写入任何 token、cookie、Authorization Header 或原始用户敏感标识；群里回复草稿默认只保留必要的技术结论，不泄露内部 token 或非必要 PII。

---

## 工作模式

脚本入口（使用 `/Users/buyi/.bun/bin/bun` 执行）：
- 飞书监听/上下文/代发：[mention_triage.ts](./scripts/mention_triage.ts)
- TD 只读 SQL 查询：[query_td.py](./scripts/query_td.py)

### 模式 A：对话内持续值守（复刻后台实时唤醒体验）

当用户说「开启 `@我` 监听 / 帮我盯着飞书 `@我`」时：

1. 用 `run_command`（`WaitMsBeforeAsync: 500`，**不要**设 `IsDaemon: true`，让它在命中后退出并自动唤醒本对话）启动一次单次阻塞监听：
   ```bash
   /Users/buyi/.bun/bin/bun run ~/.gemini/config/skills/feishu-mention-triage/scripts/mention_triage.ts watch --interval 15
   ```
   - 首次开启或用户说「从现在开始盯」时可加 `--from-now`，避免回灌历史消息；
   - 正常续起监听时**不要**加 `--from-now`，脚本会自动从 `~/.local/share/feishu-mention-triage/cursor.json` 接续，避免研判期间到达的新 `@我` 漏掉。
2. 告知用户已开启后台监听（注明任务名/过滤口径：仅直接 `@我`、默认只出草稿不代发），结束本轮等待系统唤醒（**严禁轮询或 `sleep`**）。
3. **收到后台任务返回 JSON（`status: "matched"`）唤醒后**：
   - **第一步：立刻续起下一轮 `watch` 后台任务**（不带 `--from-now`），保证研判期间不漏新消息；
   - **第二步**：解析 `mentions[]`（正文、`parentMessage`、`recentChatContext`、`threadContext`、`extractedLinks`），判断是否需要以及需要哪些源查证；
   - **第三步**：并行调用对应只读能力核查（见下方路由表），输出标准 3 段式简报。
4. 若 `status: "auth_error"`，停止续起并提示用户在本机 `crbot` 目录运行 `bun run auth` 刷新飞书 OAuth 授权。

### 模式 B：按需回查最近 `@我`

当用户说「看看最近 `@我` 的消息 / 刚才群里谁 `@我` 了」时：

```bash
/Users/buyi/.bun/bin/bun run ~/.gemini/config/skills/feishu-mention-triage/scripts/mention_triage.ts recent --lookback 2h --limit 5
```

- 命中多条时，先简要列出或优先深入研判最新/用户指定的一条；如需查看某条特定消息的更长上下文，用 `context --message-id <om_...> --context-limit 20`。

### 模式 C：经用户批准后代发回复

仅当用户明确指示“帮我发 / 代发 / 用草稿回复”（或给出修改后的文案）时执行：

```bash
/Users/buyi/.bun/bin/bun run ~/.gemini/config/skills/feishu-mention-triage/scripts/mention_triage.ts reply \
  --message-id "<om_...>" \
  --text "<最终确认文案>" \
  --confirm
```

- 若原消息在话题线程内，追加 `--reply-in-thread`；发前若需确认目标可先跑 `--dry-run`。
- 发送成功后回传 `sentMessageId` 与目标群名。

---

## 三源核查路由（按需并行，不无脑全查）

先从飞书消息与前后文提取关键线索：**产品模块 / 分支或 PR / 版本号 / 平台（Android/iOS） / 实验名 / 事件名 / UID 或设备 / 时间窗 / 链接**，再按需加载对应手册：

| 问题信号 | 启用能力 | 详细手册 |
| --- | --- | --- |
| 报错、崩溃、ANR、白屏、掉登录、接口 4xx/5xx、单用户反馈事故、发布稳定性 | **1. Sentry 指标与日志查询** | [sentry-playbooks.md](./references/sentry-playbooks.md) |
| AB 实验分流/看数、OK/EXP、登录成功率、转化漏斗、内购充值、某埋点有没有上报/口径 | **2. ThinkingData (TD) 指标查询** | [td-playbooks.md](./references/td-playbooks.md) |
| “支持不支持 X”、“现在怎么实现的”、“某分支/PR 改了没”、“客户端与服务端协议对不对得上” | **3. GitHub 跨仓代码查询** | [github-code-playbooks.md](./references/github-code-playbooks.md) |

- 复合问题（例如「线上某版本 OK/EXP 掉了是不是某次改动导致的」或「游客 AB 怎么分流、现在线上有没有数据」）应**并行**查代码 + TD/Sentry，交叉印证后再给结论。
- 涉及版本健康大盘或内购订单全量体检时，可直接联动同级技能 `loopit-release-metrics-poll`、`seedleap-sentry` 或 `loopit-iap-order-query`。

---

## 标准输出模板（每次研判固定三段）

收到新 `@我` 并核查完成后，按以下精炼结构回复用户：

```markdown
收到新的 @我 询问（后台监听已续起），已结合 <代码/TD/Sentry> 完成核查：

### 1. 收到的飞书消息
- **群聊**：`<群名>`
- **发送人 / 时间**：`<姓名>` · `<YYYY-MM-DD HH:mm>` (BJT)
- **上下文**：1–2 句话交代群里前面在讨论什么（无前文则写「独立提问」）
- **内容**：`<原话摘录>`

### 2. 核查结论
- **<结论小标题 1>**（标明依据来源：仓库/分支/文件、TD 时间窗与样本量、或 Sentry release/环境）：
  - 核心事实与数字（简洁、可复核）
- **<结论小标题 2>**（如有缺口/待确认边界，如实标出）

### 3. 可直接回复的草稿（如需代发请说）
> <1 段口语化、可直接发群里的专业答复；不带内部路径废话，不暴露密钥/隐私>
```
