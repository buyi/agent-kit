# 按游戏逐款补齐运行证据

`runtime_evidence.py` 负责整理已经发生的设备证据，不操作设备、不自动编造玩法审阅。UI由当前拥有预约的单控制器根据新UI/截图执行。API枚举只作为候选；主列表从原有实测清单逐个追加。

## 文件与来源

- 独立run目录保留 controller receipts、logcat-all.raw.txt、capture/network.ndjson、capture/cdp-events.ndjson 和CDP快照。
- 每款独立games/<顺序号>/目录，进入前保存case.json；metadata.json来自设备实际project/detail，须与项目、版本和WebView URL一致。
- 公开补充源码进入source-store；不将补充GET伪装成设备请求。bundle核对exact source hashes、sourceRefs原文、实际动作、窗口、截图和非空日志/网络。
- `capture_addon.py` 作为mitmproxy addon，必须显式设置`GAMEWAVE_CAPTURE_DIR`指向私有目录。只保存安全头，含Range/Content-Range/Accept-Ranges；早期缺少范围头的206记录不能据相同URL认定重复下载。
- 原始全量日志仅保留在私有目录；入站点前按真实App PID和窗口筛选、脱敏，网络单独标注project-id/game-site/WebView-CDP/app-common-in-window。

## 来源与行为审阅

review.json必须包含projectId、versionId、sourceHashes（本版全部源码hash）、reviewer、reviewedAt与sourceRefs（sha256+确切excerpt，建议offset/line）。analysis必填来源、引擎、玩法概述/依据、实现、实际运行范围、日志/API说明和有边界的性能候选。gameplay必填coreLoop、inputs、objective、scoring、endCondition。

设备字段包括appPid、controllerSession、deviceId、buildId和cdpSnapshot。actions逐项绑定case action id、实际receipt、后续uiReceipt、screenReceipt、screenshot、reviewOutcome和basis。finalScreen/screenshot路径属于该游戏目录；extraEvidence可追加只读状态对照、媒体状态或额外动作回执。

不能把“触摸回执成功”当作业务响应。若源码提供已审阅的只读getState，可用实际触摸前后的moves/lastEvent/速度等变化佐证；不调用游戏动作函数、不改状态/分数。不同游戏没有统一读状态接口，缺失时用截图/UI、原生日志、资源和实际场景变化交叉核对。菜单、玩法输入、阶段完成与通关要明确区分。

Hot也可能含只有外链的launcher。没有游戏或可操作创作内容时，即使按钮确实打开第三方网站，也不作为已完成游戏入表。保存独立excluded判定、项目/版本/原始源码hash、真实动作与有边界的日志/API，公开排除清单不改变主表计数/100款通知。网站导航成功、原生App打开和视频实际播放是不同结论；逐项核验，不能用真实官网首页替代游戏玩法。排除样本的原始目录/回执路径保留，下一入表序号可使用明确的独立目录（例如games/56-spinner），不要把旧截图路径覆盖成另一个项目。

最终CDP快照在全部动作、最终UI与截图回执结束后再采；bundle在写候选证据前拒绝越窗回执。实际出现过“结束快照后又读取UI”，verifier拒绝入表；保留失败报告，补采新的真实结束快照后重建并重新验证，不修改原始时间戳。trace provider根据实际主动作回执标注原生触摸适配，不将Android连续路径回执写成全部由CLI执行。

## 分阶段命令

```text
python3 runtime_evidence.py source --run-dir RUN --game-dir RUN/games/N
python3 runtime_evidence.py bundle --run-dir RUN --game-dir RUN/games/N --site-dir SITE/dist
python3 <loopit-device-harness>/scripts/verify.py evaluate RUN/games/N/case.json RUN/games/N/trace.json --out RUN/games/N/report.json
python3 runtime_evidence.py accept --run-dir RUN --game-dir RUN/games/N --site-dir SITE/dist
```

source不入表；bundle不入表；accept再次核对当前verifier结果、设备/build身份、元数据和源码hash、非空证据与真实计数，再保存旧清单并原子追加一项。缺失任一必要来源即拒绝，保留失败回执，继续补该项或将其留在待处理队列。

## 原生游戏事件与SLS上传窗口

完成review.json、原生动作与最终CDP后，可运行：

```text
python3 <skill>/scripts/runtime_events.py --run-dir RUN --game-dir RUN/games/N
```

脚本只读现有日志/捕获，核对review/metadata、成功主动作回执和最终站点，按App PID、project/version以及原生日志时间/事件时间双重过滤。输出runtime-events.json与runtime-event-uploads.json；没有匹配事件时status=not-observed，不判采集完成或补造事件。session/run标识投影成稳定分组，-1保留为unassigned，原日志行号/行哈希可回溯；缺少早期会话不等于多一个玩家/运行。

如需入表，在bundle前将这两份文件明确加入review.extraEvidence。已验收样本可独立运行交叉核对，不改变旧trace、主表或计数。现有同名输出若变化会拒绝覆盖，保留原产物后使用明确的新output-prefix。脚本不调用游戏getState/动作/reportGameEvent、不改变capability、不产生新设备输入。

事件类型本身不能证明由哪层产生。需静态审阅当前HTML注入函数/capability门控，再关联真实原生game_ready/item_purchase/run_start/run_result等回执；game_launch/game_load_result一般为宿主生命周期，本次须按实际源码区分。run结果、分数、时长与截图/玩法状态交叉核对，不把声明的verified_subset/coverage注释当执行证据。

SLS摘要仅投影已知GameWave logstore在同窗口内的HTTP状态/时刻/字节等，不公开头、查询或正文；控制行/坏行另计，压缩正文未解码就不能将某次200上传对应某条游戏事件或证明服务端消费。它与主表归属网络流/API计数分开，不能把心跳、遥测上传次数当玩法次数。

每满100款按notification-policy.json的入表口径写notifications/evidence-N.json，sent=false表示待在当前对话真实通知。若上次写清单后崩溃，下一次accept补出跨过的提醒点；不虚构准确跨过时刻。不通过外部消息工具发送通知，也不把写提醒文件当作已通知用户。

## 当前边界

初始10款为先前设备观察样本，有些仅菜单或部分操作；后续逐款新增的实际范围逐项写明。trace的pass仅证明case所声明的检查，不证明所有关卡/网络分支均已完成。来源无法确认应保留未知，模型标签不能替代渠道证据。源代码发现缺陷与设备复现缺陷分开；Canvas/DOM原生渲染也可以是确定的引擎实现，不能因没有商业引擎全局值就随意归类为Three/Unity。

公开源码的`sha256`和`bytes`指私有原始归档；JSON公开前会脱敏/格式化，另外记录`publishedSha256`、`publishedBytes`、`publishedTransformed`，以实际公开字节复核。不要要求脱敏副本与原始哈希相等，也不要因此覆盖原始归档。
公开引用片段中的嵌入式URL也要脱敏，不能只处理整个字段恰好是URL的情况。若原始excerpt带shareId/sharedByPlayer等查询身份，公开副本标记publicationRedacted与excerptScope；私有review仍保留精确原文供源哈希绑定。公开trace/report保留必要controller session绑定；不要把会话记账误删成无法验证。历史公开副本修订保留私有备份及逐文件前后hash回执，不改原10条清单或运行计数。
只读getter需要先按当前源码审阅，再将精确站点加入观察允许列表；不能对所有未知页面直接调用同名__playwaveGame.getState。保留早期观测与修复记录，操作对照使用审阅后的新快照。对状态字段先核对单位与语义（分区数/单元数/Infinity序列化/自动生成），不能把计数增长自动归给输入。
对导入包装层，先关联原生/CDP语法错误，再判断某段补丁是否实际安装；必要时提取精确inline脚本做仅解析检查（如node --check），不执行下载代码。整段解析失败时，不能将其中声明的桥接/过滤/资源改写当作生效。Canvas视觉与数据也应分别核验：在确切审阅站点可只读既有2D画布像素计数，与新截图交叉对照；不得通过clearRect/绘画函数改状态，采样开销不作性能基线。
公开证据脱敏若改变既有trace引用文件字节，先备份旧报告，再用同一case/原trace重新evaluate并更新公开报告，记录修订原因；不得伪造旧hash或修改原动作时间。本轮仅Zoo Ferry pilot因API副本脱敏需要刷新hash，重新评价仍pass。任务进度应恢复到真实待做的runtime-corpus，不能长期留在由展示修订造成的假阻塞。
