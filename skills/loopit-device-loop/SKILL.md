---
name: loopit-device-loop
description: 已过期，仅保留历史流程供查阅。新的 Loopit 设备验证使用 loopit-device-harness；显式调用本入口时也转到该技能，不执行下面的旧流程。
---

# 已过期：Loopit Device Loop

本入口已由 [loopit-device-harness](../loopit-device-harness/SKILL.md) 替代。新的设备验证读取并执行 harness 的当前合同；本文件下方仅为历史资料，不用于选择控制器、规定 OMP 会话依赖或判定新一轮验收结果。保留旧目录和符号链接仅为兼容历史引用。

Android/iOS 真机或模拟器的一次「操作 → 结果」同时留下三样证据，放在同一条宿主机时间轴上：

| 平面 | 回答的问题 | 来源 |
| --- | --- | --- |
| 服务端真相 | 服务端到底发了什么、字段长什么样 | mitmweb + `wire_tap.py`，脱敏 NDJSON |
| 客户端行为 | 客户端收到后解析/落库/分发做了什么 | Android logcat（App 进程全量）/ iOS syslog |
| 界面结果 | 界面结构与用户最终看到了什么 | accessibility tree + 截图；panel 锚点帧可辅助定位 |

OMP 的 diff 驱动验收以 `/Users/buyi/new-hope/omp/plugin/` 为入口。辅助 panel 栈在 `~/yongyue/loopit-panels/`：Android 走 `http://localhost:8083`，iOS 走 `http://localhost:8085`。设备控制以 mobile runtime 为准。

## 按代码 diff 和验收标准验证

审查候选与验收标准后，可用 [diff 分派器](/Users/buyi/new-hope/omp/plugin/dispatch-diff-case.mjs) 固定源码、影响映射和执行器注册表哈希，执行一个已注册 case；先不带 `--run` 查看选择，再带 `--run` 运行。分派记录只证明该 case 的 verdict，必须逐一处理输出的 `remainingSuggestedCases`，不可把单 case 的 `pass` 当成整个 diff 已验收。`--reconcile` 可在不操作设备的情况下校验既有报告和 verdict，写入独立的 `.reconcile.json` 并固定原执行记录哈希，不覆盖 `.dispatch.json`。

整份模拟器 diff 的收口使用 [diff campaign 执行器](/Users/buyi/new-hope/omp/plugin/run-diff-campaign.mjs)和[验收合同](/Users/buyi/new-hope/omp/device-evidence/acceptance/simulator-startup-login-20261102.json)的结构：固定源码与影响映射哈希，把全部候选明确分为双端模拟器必跑与真机待验证，逐条验收标准关联改动路径和必跑 case。执行器复用已提供的 `.dispatch.json`，顺序运行缺失 case；[汇总器](/Users/buyi/new-hope/omp/plugin/diff_campaign.py)重新核验每轮封存报告、assessment、verdict、双端覆盖和实际评估的改动路径。无关路径可在单 case 规则中以精确 `caseScopeExclusions` 标明并委派给影响映射中的其他 case，不得省掉委派 case。只有全部必跑 case 和路径检查通过，模拟器结论才为 `pass`；真机候选仍显示 `fullReleaseStatus=deferred`。命令和字段见 [OMP README](/Users/buyi/new-hope/omp/plugin/README.md)。
若 diff 的核心行为需要当前执行器无法制造的夹具（例如连接原生调试器），在合同中列入 `unresolvedCriteria`，写清路径、可观察行为和缺口。即使现有 case 都通过，campaign 仍为 `insufficient`；不能把旁路的首页可用性当成该行为已验证。
Android Feed 调试面板门控已有受 OMP 模拟器绑定的夹具：运行 [三段 launch 用例](/Users/buyi/new-hope/omp/plugin/cases/android-debug-panel-gating/README.md)，顺序验证普通 Debug 隐藏、启动前附加 JDWP 后可见、Release 隐藏。每段保留 logcat、WireGuard、accessibility tree 与截图；macOS Vision OCR 把截图像素判定作为带 SHA-256 的 launch 动作证据。若 accessibility tree 提前报告 Home，必须等截图也出现 `Home` 或 `For You` 才判定画面已稳定。三段机器规则、模型逐图判定均通过后，才可在新验收合同的 `resolvedCriteria` 中指向其封存 `reportPath`、`verdictPath`；[汇总器](/Users/buyi/new-hope/omp/plugin/diff_campaign.py)复核源码、构建、调试器顺序、截图哈希和模型逐项结论。独立用例的全仓 scope 可因其他 diff 路径未在本用例覆盖而为 `insufficient`，此时必须同时要求那些路径由其余已封存 case 验收通过；不得将其独立报告称作全仓通过。
OMP 中可直接调用 `loopit_validation_session` 的 `diff-campaign`，传 `acceptanceFile` 和执行记录路径数组的 JSON 字符串 `dispatchFilesJson`；该动作只读封存证据并返回逐 case、逐标准结论。

此流程适用于用户要求判断改动是否通过验收；下面的 panel 时间线流程仍可用于故障定位。先读 [OMP 验证契约](/Users/buyi/new-hope/omp/plugin/EVIDENCE_CHAINS.md) 和 [OMP 工具调用说明](/Users/buyi/new-hope/omp/plugin/AGENT_PROMPT.md)，以实际工具 schema 为准。启动/登录先用 `loopit_validation_session` 的 `catalog` 查询 [版本化 case 索引](/Users/buyi/yongyue/mobile-ui-case/.e2e/startup-login/README.md)；收到飞书产品文档与 H5 交互文档时，先固定双来源快照并生成可追溯 spec，再从 spec、case 和本次 diff 制定 OMP 规则。

在选 case 前可调用 `loopit_validation_session` 的 `diff-case-plan`：它固定当前仓库源码快照、case 目录、执行器注册表与[显式影响映射](/Users/buyi/new-hope/omp/plugin/diff-impact-map.json)的哈希，逐路径返回候选 case、执行器状态与未映射路径。`needs-mapping` 必须人工补全影响判断；即便全部路径命中，`needs-acceptance-review` 也只是选例建议，不能代替用户验收标准、`covers`、设备证据或最终 verdict。不要把候选集当成完整回归覆盖。

在来源 spec 选 case 前，用 OMP `case-readiness` 查询带目录、登录矩阵和执行器注册表哈希的全量就绪清单；`routable` 只代表执行路径存在，`fixture-gap`、`executor-gap`、`platform-gap` 应明确进入计划，不得把场景已定义理解成已跑通。支持 `name`、`kind`、`platform`、`routeStatus`、`offset`、`limit` 筛选分页。

一份来源 spec 可能包含多个 case。设备操作前先调用 `loopit_validation_session` 的 `source-run-plan`，传 `specFile`，核对**每个**场景的 `caseId`、平台、执行器及 fixture 缺口；`routable` 只表示能分派，不表示设备或验收通过。用 `source-split` 传原始 `specFile` 和私有 `outputDir`，确定性生成各 case 的子合同与哈希。当前双端重启执行器只接受单 case 的来源 spec；各子合同分别执行，不能把一个 case 的 `pass` 当作整份来源 spec 通过。[计划器](/Users/buyi/new-hope/omp/plugin/source_run_plan.py)固定来源、case 目录与执行器注册表哈希，来源快照变化会阻止分派。
每份子合同可用 `source-rules-compile` 传 `specFile`、原封不动的基线 `rulesFile` 与私有 `outputFile`，自动固定当前 Case 修订和来源 spec，并绑定平台 criterion。若同一 case/平台有多个 criterion，提供 `loopit-source-criterion-bindings/1` 的 `bindingsFile`。编译只证明结构映射与证据面完整；逐条核对产品/H5 含义与视觉判据，必要时增加经过审查的检查，不能让规则文件的自动生成代替语义验收。
常规入口可直接用 OMP `source-execution-prepare` 传完整 `specFile` 和私有 `outputDir`，一次完成 route audit、case 拆分、基线选择与规则编译；有歧义时传 `bindingsDir`，目录内每个 case 使用 `<caseId>.json` 显式映射。逐行检查 `status`、case spec/rules 哈希、`runnerCommand`、`requiredInputs` 和 `envOverrides`。`blocked` 需要补 route/基线/绑定；`needs-semantic-review` 仅表示结构准备好，必须核对产品/H5 语义和视觉判据后用新会话执行 runner。不要复用旧 verdict 冒充本轮来源验证。[基线注册表](/Users/buyi/new-hope/omp/plugin/source-baseline-registry.json)目前只覆盖四条模拟器 runner。
语义核对后，可写私有 `loopit-source-dispatch-review/1` 收据，固定准备结果中的 `sourceSpecSha256`、`startupCatalogSha256`、`runnerRegistrySha256`、`baselineRegistrySha256`，每个 case 写 `{caseId, rulesSha256, decision: "approved", reason}`。OMP `source-execution-dispatch` 传 `specFile`、`outputDir`、`reviewFile`、`probeRepo`、`androidBuildRecord`，从进程环境读取 QA 邮箱/OTP；它先检查全部输入、审查哈希和结果路径，再顺序运行 case 并聚合新封存 verdict。runner 退出错误或任一场景缺证据不能给整份 spec `pass`。中断后用显式 verdict 路径调用 `source-campaign` 审计，不自动复用旧结果。

所有 case 验证结束后，用 `source-campaign` 传原始完整 `specFile` 和显式的 `verdictFilesJson`（verdict 路径 JSON 数组）。它校验封存清单、报告和 assessment 哈希、来源快照、case 目录修订、同一代码快照及场景身份，逐场景/平台列出缺失或失败；只有全覆盖且各 verdict 通过才给整份 spec `pass`。重复选入同一场景的多轮 verdict 会被拒绝，需先明确选择哪一轮。

1. 从本次代码 diff 和用户验收标准制定 `rules.json`：每条标准对应明确的 `checkIds`，每个受影响的运行路径有 log、net、UI 检查及 `covers`。文档驱动验收使用生成器的 `spec-contract.json`，写入 `caseRef`、`specRef` 及各自 SHA-256，并在 criterion 上标记 `specScenarioIds`；`validation-start` 会阻止缺平台、证据面或视觉判据的场景，固定 case/spec 快照。随后先 `plan`，核对固定的 diff、规则、case、spec 场景映射和覆盖缺口，再启动 App。最终报告与 verdict 要逐场景对齐；只有旧 Markdown specRef 无机器逐场景映射。
   如果 `plan` 发现代码 diff 与 case 无关或覆盖不足，尚无 launch 时调用 `validation-abort` 并写简短原因；它封存无设备的 `insufficient` 报告。不要为了通过预检给无关路径虚构 `covers`。
2. 每台设备每次 App 进程运行建立独立 `launch-start` / `launch-end`。在启动后用 `loopit_evidence_log`、`loopit_evidence_net`、`loopit_evidence_ui` 按 launch ID、设备和时间窗口查询，记录 evidence ID、来源健康、来源归属与缺口。启动会话期间完成操作、观察及必要截图；不得拿旧会话事件冒充本轮证据。
3. 结束全部 launch、确认采集器退出后 `validation-end`，调用 `report` 与 `review`。模型对照原始 diff、验收文字、顺序证据和截图逐条写入带 evidence ID 的 assessment，再调用 `assess` 获取综合 verdict；不要把机器 `report` 的通过当作最终通过。登录后首页等末态条件在 UI 规则中使用 `observation: "last"`，并检查之后的截图。只有检查覆盖且来源连续、归属可信、行为足以证明标准时才报告通过；事件缺失、采集间隙、来源不明、网络协议不受支持或仅有旧会话重算结果时报告 `insufficient`，并指明需补哪段证据。明确的反证报告失败。

修复后新建验证会话，分别取得旧、新综合 verdict，再用 `loopit_validation_session` 的 `compare` 动作传入 `baselineValidationId`、`baselineVerdictFile`、`validationId`、`verdictFile`。只有规则、case/spec 与平台标准可比时才分析状态转移；源码快照相同的失败后通过是重跑结果，不能称为代码修复。源码改变时仍需阅读 diff 和两轮证据，不能仅凭 `fail → pass` 推断因果。

Android 模拟器或 iOS 模拟器通过 OMP 的 `loopit_simulator_open` 按序列号或 UDID 绑定，随后使用 `loopit_simulator_snapshot`、`act`、`wait`、`lifecycle`、`close`；关键 snapshot 传 `validationId` 和 `launchId` 自动入账。该入口连接模拟器专用 mobile runtime，避免本机通用 `dsh-mobile-ui` 端点绑定真机造成 `target_device_mismatch`。控制会话持有设备时不要并发运行 Maestro observer。iOS 模拟器的 HTTP 来源先通过 OMP `loopit_ios_proxy_window` 打开有时限的采集窗口，将返回的 `wireSource` 和 `port` 传给 `launch-start`；`status` 必须报告 `effectiveRouteMatches=true`，`launch-end` 后关闭窗口并确认宿主机代理恢复。窗口只改 Web/Secure Web，保留原 SOCKS 监听端口；`scutil --proxy` 不显示实际 HTTP(S) 路由时会失败并恢复，不能仅凭 Wi-Fi 配置宣称抓包有效。进程异常退出时使用 `recover`。iOS 模拟器若使用 `ios-sim-proxy`，其 HTTP 证据不能证明 XMPP/raw TCP；需要这类验收时必须有具备对应协议覆盖的采集来源。详见 [三条证据链验证记录](/Users/buyi/new-hope/omp/plugin/CHAIN_VALIDATION.md)。

iOS 模拟器新增 `LOOPIT_IOS_CAPTURE_MODE=local` 路径：OMP `loopit_ios_local_window` 用 mitmproxy `local:Loopit` 捕获本机 Simulator App 进程，`launch-start` 使用 `networkMode=ios-sim-local` 和返回的 `wireSource`。该路径要求 Mitmproxy Redirector 网络扩展在 `systemextensionsctl list` 中为 `[activated enabled]`；`[activated waiting for user]` 时只能报告采集不可用，不能冒充网络验收通过。它不改宿主机 HTTP 代理，HTTP 仍需匹配 App 设备 ID；TCP/XMPP 由独占的模拟器和进程选择器归属。每段结束要 `close` 或 `recover`，并用本段实际流量、日志、UI 和截图交叉验证。此路径在真实扩展启用前仅有单元测试，尚未获得设备实测通过。

Android 原生代码 diff 不能只靠 Metro 绑定：先用 `plugin/build_record.py` 从固定源码构建 APK，再用 `loopit_simulator_install` 在已绑定模拟器上检查包名、签名并保留数据重装。启动会话同时传 `metroPort` 和 `buildRecord`；OMP 会在 launch 开始和结束比对设备已安装 `base.apk` 的 SHA-256 与构建产物，并把 `runtimeCheck.kind=metro+android-apk` 写入报告。安装身份检查返回 `blocked` 时不得继续执行验证。当前 Android `dumpsys package` 可能用 `appId` 而非 `userId`，mobile runtime 已兼容两种字段。

要检验 Android 冷启动而不让 Expo Dev Launcher 介入时，使用 `plugin/build_android_standalone.sh` 构建 `stagingRelease`，再用 `plugin/build_record.py` 记录源码、APK 和内嵌 JS 哈希。运行 `LOOPIT_ANDROID_STANDALONE_STARTUP=1 LOOPIT_STANDALONE_BUILD=1` 的邮箱登录及进程重启编排器；launch 只传 `buildRecord`，不传 Metro 端口。报告必须确认启动前后安装 APK 字节不变，并以本次 `a_launch` 的 `ota_launch_type=embedded` 证明实际运行内嵌 JS。此构建的 `FeedLog` 不输出 `[paging] setFeedData`，因此独立包规则通过非空 `game_feed_flow` 响应、可见 `feed-action-like` 节点和最终截图确认 Feed 呈现；调试包仍检查原生日志。安装工具若报告 `replace_install_failed`，先回读安装包 SHA-256、UID 和首次安装时间；仅在三项均匹配时把安装后置条件视为已验证。

需要同一 validation 覆盖 Android 独立包与 iOS 模拟器时，增加 `LOOPIT_MIXED_DUAL=1`；这会为 iOS 启动同一源码快照的 Metro，并要求两端各有邮箱登录、进程重启 launch。iOS 模拟器代理只证明 HTTP，不能把它描述为 WireGuard 或 XMPP 证据。

邮箱登录模拟器样例可运行 [双端编排器](/Users/buyi/new-hope/omp/plugin/cases/email-login/run-dual.mjs)：它在同一 validation 中使用 `requiredPlatforms` 要求 Android/iOS 各有独立 launch，分别从邮箱入口走到 OTP 校验和 Home。QA 邮箱与验证码只通过进程环境注入。执行器在每个正式 launch 前准备已登出状态，固定同一源码快照与跨平台规则。首页网络检查使用 `/api/v1/game/game_feed_flow`，并用 `arrayLengthMin` 要求 `resBody.data.feeds` 非空；`list_game_projects` 的 `draft_only` 请求是草稿列表，不能代替首页 Feed。Android 还要求真实 Feed 响应之后的原生 `setFeedData` 日志。机器报告之后仍需 `review → assess`；若最终截图只有骨架屏或被开发诊断层遮挡，不能因 OTP HTTP 200 和 `home-game-surface` 节点就宣称完整体验通过。

当前双端模拟器完整邮箱旅程单独使用 `login.email.simulator.existing-user.success`，由 `dispatch-diff-case.mjs` 显式分派；它不是要求真机的登录发布 case。Android test 环境使用 WireGuard 和源代码绑定的独立 APK，iOS prod 环境使用 HTTP 代理；对 iOS XMPP 不作通过声明。该 case 在正式 launch 前仅清空目标 Android QA 包的数据并预授予通知权限，以固定登出夹具且避免系统弹窗中断。若仍出现通知权限弹窗，留诊断截图后阻断；陌生前台 App 也阻断。Android 登录后若出现首次使用引导，应按画面提示有界上滑，再以最后 UI 树和截图证明引导消失。mobile runtime 的 `app_drift` 必须算操作失败；`indeterminate` 需要通过随后 App UI 与同一 launch 的已归属网络响应复核，不得盲目重发 OTP。查看封存的原始报告与模型 verdict，单次运行失败不可用改规则后的 `recheck` 冒充通过。

已登录进程重启使用同一个编排器并设置 `LOOPIT_RUN_STARTUP_RESTORE=1`；见 [重启用例](/Users/buyi/new-hope/omp/plugin/cases/startup-process-restart/README.md)。一个平台先有邮箱登录 launch，再有停止进程后的重启 launch。`launchRole` 隔离两段规则，`sessionChecks` 比对两段已归属握手的账号字段，报告只留下是否一致及证据 ID。若开发构建冷启停在 Expo 服务器选择页，作为真实失败留图并报告，不代替用户选择服务器后宣称自动恢复。

已登出冷启动登录墙的双端入口见 [登录墙用例](/Users/buyi/new-hope/omp/plugin/cases/startup-signed-out-cold-wall/README.md)。它把登出准备和进程停止放在测量窗口外，再按平台开独立 launch；[双端报告](/Users/buyi/new-hope/omp/device-evidence/validation-sessions/validation-20261102-060413-94b40b1e/report.json)与[Grok verdict](/Users/buyi/new-hope/omp/device-evidence/validation-sessions/validation-20261102-060413-94b40b1e/verdict-c5d3d7462c88.json)对当前文案 diff 均为 `pass`。`u_login_pv` 是登录墙曝光，禁止把包含 `u_login` 的子串匹配当成成功登录；使用精确网络事件名。该轮尚无飞书/H5 来源 spec，不能代表双来源验收。

桌面图标启动的双端执行器见 [图标用例](/Users/buyi/new-hope/omp/plugin/cases/startup-icon-to-home/README.md)。Maestro 在 runtime 释放设备后按 Home、寻找系统桌面图标并点击；[四段 launch 报告](/Users/buyi/new-hope/omp/device-evidence/validation-sessions/validation-20261102-052145-1f2a9a8b/report.json)和[Grok verdict](/Users/buyi/new-hope/omp/device-evidence/validation-sessions/validation-20261102-052145-1f2a9a8b/verdict-987c5ec7b9f2.json)对 Android/iOS 的登录、图标启动及跨 launch 同账号检查均为 `pass`。这轮仍缺真实飞书/H5 来源 spec；文档到达后须按新合同另开会话验证。
正式 launch 内运行该动作时，调用 `ui-action-ingest` 传 `validationId`、`launchId`、`flowFile`、`junitFile`、`traceFile`、`iconLabel`；它核对设备/App、成功命令与时间窗，生成可引用的 `ui-action` evidence ID。Android JUnit 报 AVD 名，采集器从绑定的 adb serial 查询并严格比对。规则可要求 `source=ui-action`、`kind=maestro-desktop-icon-tap`，但仍必须有 log、wire、UI 树及末态截图。旧失败会话保持封存，新会话独立复验。

如用 OMP 内的 Grok 4.7 自动复核，明确选择 `xai-oauth/grok-4.7`，并让模型经 `loopit_validation_session` 的 `review`、有界 `query` 和 `assess` 读取与提交证据；本机 US/global Grok 4.7 别名会走 Bedrock，可能因 AWS 凭证返回 403。OMP 模型产出的 verdict 仍须核对其 assessment 文件、全部 witness、截图哈希和实际工具调用，不能只相信模型的末句总结。

## 设备控制入口：mobile runtime

真机验证先发现当前会话是否连接 `dsh-mobile-ui`
（mobile runtime）的类型化工具；模拟器的 OMP 验收使用上一节的专用入口。使用 `device_open` 明确绑定目标设备、平台和 App，
核对返回的设备身份、真机/模拟器类型与可读画面。之后用 `ui_snapshot` 取得新 revision，
用 `ui_act` / `ui_wait` 操作和确认结果；安装、重启、冷启使用
`mobile_app_install` / `mobile_app_reload` / `mobile_app_lifecycle`，取证使用
`mobile_evidence_start` / `mobile_evidence_collect`，最后 `device_close`。
冷启只在 runtime 确认进程已停止后使用 `cold_start`，前后台切换不能冒充冷启。
遵守 revision、目标 App 与操作结果的校验；状态不确定时重新 snapshot，不盲目重放。
用户指定模拟器时只绑定模拟器；切换到真机必须有用户任务依据。

`agent-device`、WDA/iphone-use、device-mirror 的点击接口是底层实现或历史入口，
不直接用它们控制设备。ADB/CoreDevice、panel 与日志接口可做只读健康检查和辅助取证，
不能替代 runtime 的设备会话、操作与截图。当前会话既没有通用 mobile runtime 工具、也没有可用的 OMP 模拟器入口时，
明确报告连接缺失及无法完成的设备步骤，不悄悄回退到底层 CLI。
`references/real-device-pitfalls.md` 的直连操作记录只用于辨认历史故障，
本节设备控制优先于其中的旧入口。

## 什么时候用

- 业务开发：桥接/解码服务端新字段前，先拿真实报文，不按文档或想象写形状
- bugfix：「没显示 / 没更新 / 显示错 / 偶现」这类要看端到端链路的问题
- 修复验证：同一操作修前修后各跑一轮，对比时间线与截图
- 不适用：纯逻辑可单测复现、与服务端和设备状态无关的问题——直接写测试

遇到 iOS 真机控制/解锁/开发者验证、Clash 与 WireGuard 切换、日志名单及上传取证时，
按需读 [真机操作与 Logan 验证陷阱](references/real-device-pitfalls.md)。构建轮次、旧退出码
及签名/启动阶段的问题使用 `loopit-dual-platform-build-install`，不要用历史产物填补本轮证据。

上传 runtime/local 日志、按 DID 或 UID 线索查询既有上传、或补充结构化关键日志时，
使用 [loopit-runtime-logs](../loopit-runtime-logs/SKILL.md)。
后台查询不是远程拉取手机文件，UID 名单也不等于 UID 查询索引。

## 0. 健康检查（每次 device loop 的前置门槛）

需要 panel 的三面联动取证时运行：

```bash
~/yongyue/loopit-panels/status.sh
```

每次开始复现或验收前先建立 mobile runtime 目标会话并检查画面与 App 身份。需要三面联动取证时再检查目标平台的 panel、抓包和日志链路；缺失的证据面应单独报告。

- **使用 panel 辅助取证时，主面板与子服务分开检查。** Android 要求 `panels-android :8083` 可访问、`device-mirror :8787` 显示 `http=200`、`mitm-android :8082` 正在监听；iOS 要求 `panels-ios :8085` 可访问、`mitm-ios :8084` 正在监听。面板页面自身返回 200 不代表 iframe 子服务正常。
- **确认设备连接。** 以 mobile runtime 的 `device_open` 和 `ui_snapshot` 返回的设备身份、当前 App 与画面为操作依据；Android `adb devices -l`、iOS CoreDevice/UDID 可辅助只读核对。真机与模拟器分别记录，不把默认目标或历史 session 当成当前设备。另行检查 logcat/syslog，控制通道可用不等于日志通道可用。
- **区分 ADB 权限错误与设备掉线。** 若 `adb devices`、镜像启动或 ADB daemon 返回 `Operation not permitted`，这表示当前执行环境没有宿主机 ADB 权限，不能据此判定手机未连接；用获准的宿主机权限重跑设备检查，再确认 `adb devices -l` 中设备为 `device`。不要让 device-mirror supervisor 在 ADB 不可用时无意义地循环重启。
- **需要 WireGuard 业务抓包时确认当前有流量。** 查看 `status.sh` 的 `wire:<port>` 事件数和最后事件时间；若事件为 0 或时间明显过旧，先在设备上触发一次无副作用的联网操作，再查 `http://localhost:<panel-port>/wire/query?after=5m&limit=1&brief=1`。仍无新事件时，先让用户检查/重连 WireGuard，不开始 device loop。WireGuard 隧道显示已连接但没有新 wire 事件，不算抓包链路健康；无需 wire 的模拟器局部验证不以此为门槛。
- **确认目标业务链路可达。** 对 API/XMPP 相关验收，在已登录应用里刷新一个无副作用的页面，确认 REST 请求收到 HTTP 响应（不能是 `httpStatusCode=0` / `Network request failed`），并确认 XMPP 完成认证与 bind、连接保持可用；客户端日志不得仍处于 `EndpointConnectionException` 重连循环。WireGuard 有流量但目标 API/XMPP 不通时，先记录为环境/网络阻塞，不把后续功能失败归因给产品代码。
- **失败时先恢复并重查。** 本机子服务 DOWN 时运行 `~/yongyue/loopit-panels/up.sh`，随后重新跑 `status.sh` 并逐个检查目标平台依赖；不要仅凭启动脚本打印“start”就判定健康。若执行器会在一次性命令结束时清理后台子进程，就在持续的本地终端/进程会话中运行服务，并在启动命令返回后再次检查端口和健康 URL。三面证据仍有缺失时不声称完整 device-loop 验收；可继续已授权且不依赖缺失通道的局部验证，例如用 mobile runtime 截图、App stdout/stderr 和本地日志验证上传。明确替代来源及其覆盖范围，不能把局部成功提升为完整 syslog / 三面验收。

检查通过后再按下一节启动取证窗口。会话结束时若任何健康项中途变为不可用，在 `session.json` 警告和最终结论中注明证据缺口。

## 1. 复现：开一个取证会话

1. 使用 mobile runtime 的 `device_open` 绑定目标，`ui_snapshot` 记录初始状态；
   调用 `mobile_evidence_start` 建立取证窗口。
2. 通过 `ui_act` 执行目标操作，`ui_wait` / `ui_snapshot` 核对界面；需要冷启时使用
   `mobile_app_lifecycle` 并检查进程与前台回执。用 `mobile_evidence_collect` 留截图和日志。
3. 需要 panel 的 wire 时间线时，可另开 `http://localhost:8083/evidence`（iOS 为
   `8085`）会话，用 `/note` 标注操作、`/wire/wait` 等待事件、`/stop` 收尾；
   这些接口只负责辅助取证，不执行 UI 点击。
4. 收齐结果后调用 `device_close`，报告 runtime 和 panel 各自的证据路径与缺口。

使用 panel 辅助取证时，会话目录为 `~/yongyue/loopit-panels/evidence/<时间>-<label>/`：

- `timeline.md` —— **先读它**：WIRE / LOG / SHOT / FRAME / NOTE 按毫秒排好，XMPP 与 HTTP 带摘要
- `shots/`、`frames/` —— 用 Read 直接看图；FRAME 行写明锚点事件和取帧来源
- `wire.ndjson`、`logcat.ndjson`（App 全量）、`logcat-system.ndjson`（系统 E/F）、`syslog.ndjson`（iOS）
- `session.json` —— 元数据与警告；警告说明哪一面证据缺失，结论里要如实带上

start 可选参数：`anchor=/configuration|conversations/`（自定义哪些 wire 事件后留帧，默认=服务端下发的 message + 所有业务 HTTP）、`frameDelay=1500`、`focus=^(LoopitIM|MyTag)`（时间线摘哪些 tag，W/E/F 总会摘）、`maxMinutes=30`。

## 2. 定位：按四层找断点

对着 timeline.md 从服务端往 UI 走，第一个「该有没有」的地方就是断点：

1. **服务端**：WIRE 里有没有预期事件？字段、缺省（键缺失 / 空串 / null / 空数组）、类型、嵌套 JSON 字符串是否和客户端假设一致
2. **接收/解析**：事件到达后 LOG 里有没有对应解析日志？有无 W/E、`dropped`、decode 失败、类型不匹配
3. **落库/状态**：写入日志是否出现；必要时拉本地库核对（Android：`adb exec-out run-as com.seedleap.loopitapp cat databases/<db>`，连 `-wal`/`-shm` 一起拉到 scratchpad 再 `sqlite3`）
4. **UI**：锚点帧 / 截图里界面是否变化；刷新接口有没有被调用、返回后界面是否更新

查细节：

```bash
curl -s "$B/query?source=logcat&tag=LoopitIM&level=WE"            # 当前/最近会话的日志
curl -s "$B/query?id=<会话id>&source=logcat&grep=conversationId"  # 指定会话
curl -s "http://localhost:8083/wire/query?after=<ms>&ns=muclight:0%23configuration"   # 完整 stanza
curl -s "http://localhost:8083/wire/query?after=<ms>&kind=http&path=/conversations"   # 完整 body
```

wire 查询参数：`after/before`（毫秒 | `90s` `5m` | `14:30:05`）、`kind`、`grep`（`/正则/`）、`path`、`name`、`dir=in|out`、`ns`、`limit`、`brief=1`。

## 3. 固化：真实报文 → 失败的测试

- 把会话里的真实 stanza / JSON 摘成 fixture（去掉或替换用户 ID、昵称、群名等个人信息；进仓库前问用户）
- 在断点所在层写一个用该 fixture 复现问题的测试，确认它先失败
- 遵守仓库规则：规则变更先改 spec；动代码前先说明改法（文件 × 做什么 × 影响面 × 不动什么）；新名字先过命名合同

## 4. 修复后验证：同一操作再跑一轮

- 按仓库既有方式重新构建，并用 mobile runtime 安装/重启；用新 label 开会话（如 `公告横幅不显示-修复后`），做同一个操作
- 对比两轮 runtime 证据；使用 panel 时再对比两份 timeline.md，确认断点那层是否出现预期的 LOG / 状态 / 画面
- 用 mobile runtime 截图/锚点帧对比修前修后

## 5. 汇报

- 结论按四层写：断在哪一层、证据是哪几行（时间 + 来源）、截图路径
- 明确区分：真机验证过的 / 只有单测覆盖的 / 证据缺失的（带上 session.json 的警告）
- 注明实际 API host、测试/正式环境、匿名/登录态与时间；不根据 App 名称或 APP_ENV 猜环境，不把一个接口/身份的结果泛化到其他接口/身份。不贴大段报文，引用会话目录

## 安全

- wire、logcat、syslog 落盘前已脱敏（Authorization/Cookie 不记录；敏感键、JWT、Bearer、SASL 内容、长 base64 替换为 `[REDACTED]`），会话目录可以直接读
- 不绕过它们去 mitmweb 原始 flows 里取请求头、登录响应、SASL；回复、文档、fixture、提交里不出现 token/cookie/JWT/密钥
- `~/yongyue/loopit-panels/wg/` 含 WireGuard 私钥，永不读取或输出

## 已知限制

- Android 帧缓冲只在画面变化时出帧、只留 15 秒；静止画面上锚点帧会退回 adb 截图（FRAME 行会标注）
- logcat 缓冲 180 秒，会话期间每 2 秒增量落盘；device-mirror 中途挂掉（USB 重新枚举触发 EPIPE，看门狗 3 秒重起）会在警告里记缺口
- USB 重新枚举后 device-mirror 截图可能一直 500（沿用旧 adb transport），会话截图自动退回直连 `adb exec-out screencap`，警告里注明
- iOS syslog 时间是 Mac 接收时刻（未做设备时钟校准）；截图/画面异常时通过 mobile runtime 重新观察并核对目标绑定与坐标换算，不直连 WDA 补控
- wire 只记录 mitmweb 带 addon 启动之后；更早的流量用 `mitmdump -n -q -r ~/yongyue/loopit-panels/flows/<file>.mitm -s <addon>.py` 离线读（长连接要连接结束后才写进 .mitm）
