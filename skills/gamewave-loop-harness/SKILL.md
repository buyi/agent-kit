---
name: gamewave-loop-harness
description: 采集和分析 GameWave Hot 信息流、游戏源码、引擎、玩法、来源及制作渠道，关联 API 与 Android WebView/原生日志，并生成可追溯的证据目录与进度页。用于 GameWave 批量研究和设备取证，不将静态下载冒充实机执行。
---

# GameWave loop harness

结合 [Loopit device harness](../loopit-device-harness/SKILL.md) 的单控制器、设备预约、动作回执和 v2 trace；本 skill 增加 Hot 枚举、源码归档和制作渠道分析。长任务由现有 [agent-workflow](../agent-workflow/SKILL.md) 保存原始要求与验收，采集程序只执行有期限的数据工作，不充当模型守护程序。

## 先固定采集合同

记录用户指定的时长、数量、入口、设备、空间预算与计数单位。默认不启动 24 小时或批量任务；这些需来自实际授权。已授权的同一目标持续有效，主机沙箱权限仍由工具处理。

数量按不同 `project_id` 计算，版本另记。分别显示发现数、源码完整归档数、质量验收数、玩法语义审核数、来源确认数和设备实测数。静态资源、页面刷新、重复推荐、版本、心跳均不得充作不同游戏。

当前可复用入口：`POST https://api.neon-arcade.ai/loomix/discover/for_category_v2`，请求体 `category_id=hot,page_num,scene=discover,include_collections=false`。使用一份固定采集 profile，保留实际 header 配置和与 App profile 的差异；public/no-auth 结果不能称为某用户 App 个性化列表的完全复现。详细字段与质量口径见 [evidence-contract](references/evidence-contract.md)。

## 启动、检查与恢复

随 skill 附带的 `scripts/campaign.py` 使用 Python 标准库：

```bash
python3 <skill>/scripts/campaign.py start --run-dir <private-run-dir> --hours 24 --target 5000
python3 <skill>/scripts/campaign.py status --run-dir <private-run-dir>
python3 <skill>/scripts/dashboard.py --run-dir <private-run-dir> --port 18771
```

只有用户已授权上述时长/数量时才使用示例数值。`start` 对已有配置拒绝重复创建；`resume` 复用数据库、分页 checkpoint 和原截止时间，不延长任务。重复执行前观察 worker lock 与真实进程；`stop` 写入本次目录的 STOP，待当前操作归档后退出。不要杀死其他采集器、修改系统代理或回收其他任务的设备。

运行后先检查首批真实输出与 HTTP/API code，展示可浏览的流程，再扩大。当前程序默认 2 个源码 worker、全局 2 请求/秒、100 个待处理队列、16 MiB 单文件、每游戏最多 80 个声明/发现源码、至少保留 20 GiB 空间。上限触发必须记为 `partial`，不能改为完整。JSON 和 gzip blob 原子写入；源码按原始字节 SHA-256 存储并去重，SQLite 保存游戏、分页和请求账本。

按 `Retry-After`/指数退避处理 429/5xx。401/403 留存访问阻塞，不换身份规避。3 个连续空页、50 个无新 ID 页或明确分页上限触发阶段耗尽记录，之后在授权窗口内低频刷新。到期或 STOP 后写真实终态；数据不足不凑数、不声明目标完成。采集不执行下载的 JS/WASM，也不创建游戏、发评论或修改服务端业务状态。

## 主列表入表与设备执行合同

用户要求逐款运行时，API 枚举仅建立候选队列，源码下载仅建立静态归档。两者不能代替实际操作，不得当成设备采集完成数。沿用已有的实测清单，逐款补齐后原子追加；未补齐的候选不出现在主游戏列表。进度通知默认按用户要求的同一完成口径计数，本次每 100 款指入表的设备证据游戏。

新增入表至少同时满足：设备入口与项目/版本匹配；源码及哈希；实际运行引擎；玩法操作回执与状态变化；新截图；归属该 App/游戏窗口的原生日志、WebView 事件、捕获网络；游戏概述与来源/制作渠道依据。来源未知可以明确写未知，日志或网络缺失则保持待补。网络已捕获但没有游戏自有 API 时，应陈述已执行操作窗口内未观察到，把宿主心跳与游戏 API 分开，不能造业务请求。

先启动 logcat、HTTPS 代理和 CDP 监听，再进入游戏。Hot 网格没有 WebView target 时，记录真实空列表与监听就绪，进入后核对 CDP attached；首批请求由已就绪代理补足。根据每款新 UI/截图选择操作，不批量盲点固定坐标，不把仅菜单加载写成已玩核心玩法。报告实际到达的状态和未覆盖阶段，判定 trace 的 pass 只证明声明的检查。

恢复旧录屏占用时，先用原会话 stop / device release 的正式恢复接口。仍阻塞时，只能在 CLI 证明 exact owner 已退出、无 screenrecord 进程、旧 manifest 不存在、所有 manifest-owned 视频已哈希归档后，保留原始资源描述和失败回执并做有记录的人工对账；不得删其他会话资源或伪造 fence/录屏结束状态。

逐款证据包、设备输入验证与入表命令见 [runtime-evidence](references/runtime-evidence.md)。

## 每款游戏的研究

1. 保存真实 `entry_url`、封面、项目/版本、接口回执和原始源码哈希；跟踪 HTML script、声明的文件、模块和相关 JSON/WASM。缺失依赖、截断、失败、重复下载都保留。
2. 引擎根据实际运行全局值、引擎导出、源码/资源指纹确认。React 是 UI 框架，Neon 是宿主 SDK；它们不自动等于渲染引擎。无法确认小版本时保留未知。`sourceGraphComplete` 只表示已声明/发现的源码范围，不等于已取回所有运行时动态资源。
3. 概述优先保留项目描述。玩法草稿提取目标、核心循环、输入、得分、结束条件及本地/多人状态；每条保留依据。仅关键词命中要写为线索，不把 jump/level/WebSocket 字符串写成已验证玩法。未经源码语义或设备审阅的记录保持 `needs semantic review`。
4. 来源与制作渠道分开：manifest 的 provider/source/shareUrl/downloads 可作直接导入记录；SDK、Logo、域名为来源线索；模型标签不能证明整款由 AI 重写。来源未知就保留未知，来源证据也不代表授权已核实。
5. 完整结论按引擎、直接导入来源、宿主 shim、资源本地化、空实现能力、生成/发布元数据分组；避免仅凭画面或标题推断 Roblox 原生兼容、自动转换或作者身份。

## 设备日志与 API 全景

设备链路必须读取 Loopit device harness：使用已审核的 `agent-device 0.21.1`、独立 stateDir、明确 serial 和全程 reservation。先启动 logcat 与 HTTPS/CDP 采集，再执行动作。优先语义目标；画布目标基于新截图。源于用户手动操作的进入事件不得伪装成自己的动作回执。

每个运行样本保留 case/trace/report、设备与 APK 身份、UTC 窗口、UI/截图、原生日志、控制台、API 和资源发起者。API 按项目 ID、站点、CDP initiator 和时间关联；账户、心跳等通用 API 单独标记。HTTP 200 与业务 `code` 分别记录；预加载与实际进入分开。设备抽样范围需显式列出，不能按下载数补造日志。

关键已知取证点和故障处理见 [gamewave-findings](references/gamewave-findings.md)。收尾恢复本任务改过的代理、停止已核实归属的采集进程、释放预约，保留失败回执。录屏陈旧 PID 先核实进程和清单，不强杀；只回收本任务 manifest 列出的片段。不要输出或上传 token、Cookie、签名密钥和原始身份字段。

## 验收与交付

```bash
python3 <skill>/scripts/campaign.py audit --run-dir <private-run-dir> --min-games 5000 --require-finished
```

审计实际解压并核对源码哈希。默认 audit 任务验收要求绑定项目、版本和完整源码哈希的语义审核；仅结构检查需显式 --structural-only，不得作为任务完成依据。审阅者用 review --review <receipt.json> 提交核心循环、输入、目标、计分、结束条件、引擎与来源判断及源码 refs；不支持的细节明确保留未知。`audit` 未通过、窗口未结束、源码缺口或来源未知均要如实报告。结束时输出独立 ID 数、源码覆盖/失败、引擎分类、玩法审核、来源可信度、设备覆盖、空间与退出原因，并提供可点击表格/证据链接。性能建议区分运行故障、源码风险与实测瓶颈；不虚构 FPS、CPU、GPU 或改善百分比。
