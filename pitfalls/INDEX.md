# Pitfall Index

## Timeline（按日期倒序）

### 2026-12-03
- [ThinkData 指标归因先核原始时间线：`p_slide` 触发 `analyticsEventQueue` 满批 `await flush()` 阻塞 `p_exp` 3~4s 造假慢尾与 A/B 误判](cards/2026-12-03-analytics-flush-stalls-p-exp-and-ab-attribution-trap.md)
- [Git Worktree 打 Android `stagingRelease` 包两连坑（`node_modules` 软链炸 Metro / release 无视 `setprop`）+ NativeFeed 切页与超时边界红线](cards/2026-12-03-worktree-android-release-build-and-native-feed-boundaries.md)

### 2026-12（近期）
- [Android Fabric 动态无障碍属性缺 `collapsable={false}` 触发运行期 Unflatten + Reanimated 同帧提交 → 纯粉屏僵死](cards/2026-12-android-fabric-unflatten-reanimated-pink-screen-freeze.md)
- [设计阶段只画理想内核 + Happy Path → 纯状态机 100% 全绿仍爆 20 个跨层影子状态与五出口真问题](cards/2026-12-design-happy-path-glue-shadow-state-five-exits.md)

### 2026-11-28
- [Android 双引擎控制面真机黑屏与“假绿”验收三连坑](cards/2026-11-28-android-dual-engine-black-screen-and-false-green-verification.md)

## Local Machine

- [Android Studio Gradle cannot start node](cards/2026-05-android-studio-gradle-node.md)
- [Claude Code downloaded binary vs npm global package](cards/2026-05-claude-code-download-vs-npm.md)
- [Markdown 含反引号经 "$(cat)" 传 CLI 被 shell 执行（用 subprocess list 形式）](cards/2026-05-shell-backtick-markdown-cli.md)
- [bash 3.2 `$VAR` 后紧跟全角标点 + set -u → "VAR�: unbound variable"（中文插值一律 ${VAR}）](cards/2026-07-bash-var-cjk-punctuation-set-u.md)
- [升级不生效三连查：PATH 影子(双 npm prefix) → wrapper 委托平台包 → 常驻守护进程复用旧二进制（codex/nvm/hermes 实例）](cards/2026-07-upgrade-not-taking-effect-trinity.md)
- [Smack ReconnectionManager 网络切换后永久挂死（reconnecting_in 停发=循环死；救援=网络恢复边沿+宽限 watchdog+全新连接重建，半死连接必须 instantShutdown）](cards/2026-08-smack-reconnectionmanager-permanent-wedge-after-network-flip.md)
- [JVM 不读 HTTP_PROXY 环境变量 → Gradle 直连 dl.google.com 报成「TLS handshake terminated」（curl 通但构建不通；修在 ~/.gradle/gradle.properties 的 systemProp.\*）](cards/2026-07-jvm-ignores-http-proxy-env-gradle-tls.md)

## Agent Tooling / 飞书 lark-cli

- [Chrome MCP 滚动后截图空白 → 用 fullpage + DOM 坐标裁剪（fullpage 图约 1/4 缩放且右侧留白；eval 对象必须 JSON.stringify）](cards/2026-10-20-chrome-mcp-blank-scroll-screenshot-fullpage-crop.md)
- [DSH start() 返回 ≠ MCP 工具已注册 → 首个 prompt 看不到 mobile_ui 工具（ready marker 握手；MOBILE_TOOL_READY_TIMEOUT/FAILED）](cards/2026-10-dsh-mcp-tool-registration-race.md)
- [codex exec 的 approval_policy=never 拒绝 MCP 工具 → server 级 default_tools_approval_mode="approve"（非 dangerously-bypass）](cards/2026-10-codex-mcp-approval-never.md)
- [lark-cli 操作 wiki/sheet：先 get_node 解析 + 分批授权 scope](cards/2026-05-lark-cli-wiki-sheet-scopes.md)
- [mobile-ui-runtime close() 收裸 sessionId 字符串而非 {session_id} 请求体（同一 SDK 的 open/snapshot 收对象，按 RPC 形状传参会错位）](cards/2026-10-mobile-ui-runtime-close-session-id-signature.md)
- [RN/Expo JS console.log 只到 Metro，不进 Xcode/os_log/idevicesyslog/simctl（真机看 JS 日志找 Metro）](cards/2026-06-rn-console-log-metro-not-native.md)
- [工作区混入别人未提交 WIP：commit 只 stage 自己 + 验证「测试为什么变绿」（禁 git add -A）](cards/2026-06-git-working-tree-foreign-wip-commit-scope.md)
- [旧分支 + 没 fetch 的 origin/* → 「这功能从来没做过」证据充分但整体为假（squash 抹掉 commit 身份要按内容判；cherry-pick 冲突=对方独立改过，先三路对账）](cards/2026-08-git-stale-branch-view-duplicate-work.md)
- [import 清单 ≠ 调用证据：grep -l 找到文件后必须落到「哪个符号、谁调用、谁挂载」（usePoolMedia 死码误判成活路径）](cards/2026-07-import-list-not-call-evidence.md)
- [全仓审计只搜 src/ app/ 漏掉根级 components/ → 三次误判孤儿路由（共享盲区的 N 次确认≠N 重证据；普查从仓库根搜 + tsc 兜底翻案）](cards/2026-07-repo-sweep-missed-root-level-dirs.md)
- [Claude Code 沙箱禁止从工作目录外 cp/cat/ls、gradle-wrapper.properties 判为敏感文件 → jar 用 `git show` 取、properties 用 java 起 GradleMain 跑 `wrapper` 任务生成（外部目录探测用 Glob/Read）](cards/2026-09-claude-code-sandbox-cannot-copy-outside-cwd-gradle-wrapper.md)
- [uiautomator dump 属性固定顺序 text 在 class 前 → `class=…[^>]*text=…` 单正则永远不中（DoD 脚本误判「不是 TextView」；先切节点再双条件 grep）](cards/2026-09-uiautomator-dump-attr-order-text-before-class.md)

## Loopit (leap_loopit_rn)

- [Google OAuth client 类型 ≠ 平台 = 「谁兑换+藏不藏得住 secret」：serverClientId 必 Web 型（填 Android 型→DEVELOPER_ERROR）；浏览器 PKCE 必 Android 型+勾「自定义 URI 方案」；code 绑定授权 client_id 禁混搭；正式化=服务端回调+302 弹回](cards/2026-07-google-oauth-client-type-mental-model.md)
- [RN dev「改动不生效」双坑：USB 掉线清空 adb reverse → App 跑内存旧 bundle；Metro 启动时固化 app.config extra → 改 .env 必须重启 Metro](cards/2026-07-rn-dev-change-not-taking-effect-adb-reverse-metro-env.md)
- [RN 新架构 dev 包连续重载撞上 ~60s bundle 加载窗口 → 卡死启动屏（进程活 + JS 线程 id 变了 + 界面树无 RN 视图；`JavaScriptContextHolder` null → "main" not registered → stopSurface failed；热重载救不回必须冷启；卡住先 `logcat -d` 落盘，禁先 `logcat -c`）](cards/2026-09-rn-bridgeless-dev-reload-race-stuck-splash.md)
- [OAuth 回跳 URL 被 expo-router 当路由 → Unmatched Route；前台深链走 useDeepLinkInterceptor 不经 +native-intent，正确收口是 DeepLinkIgnorer.ROUTING_BYPASS_PATHS](cards/2026-07-expo-router-oauth-redirect-unmatched-route.md)
- [`Account.isLogined` 担保不了 profile 就位 → 冷启动前 5.4 秒**整批 11 类埋点** user_id 为空（认证数据 vs 业务数据分属三条 MMKV key；同一 view_id 先空后有实锤）](cards/2026-07-loopit-islogined-not-profile-ready-empty-uid.md)
- [「瞬时登出帧」防抖窗口是一次性闩锁 → 登录成功后永久失效，冷启动埋点身份 600ms 内反复被摘（`setUserId(null)` 在 TD/AF/Sentry 是 logout 语义非置空；跨三月两作者的注释契约漂移）](cards/2026-07-auth-settle-window-one-shot-latch-clears-analytics-identity.md)
- [想「只清 profile 保留登录态」？先看存储引擎：MMKV 同实例不同 key，adb / pm clear 只能整删（key 级删除只有进程内 JS API 给得了）](cards/2026-07-mmkv-same-instance-keys-no-surgical-adb-clear.md)

- [useDeferredValue 拖慢 native 生命周期信号 → 顶 tab 切回黑闪 ~1s（deferred 只配渲染优先级，freeze/thaw/visible/audio 控制信号一律即时值；tag_commit vs setScreenVisible 时间差实锤法）](cards/2026-07-usedeferredvalue-lifecycle-signal-lag.md)
- [RN 百分比高度进不了虚拟化列表 cell：双层嵌套水平 pager 高度塌 0（数据全通但 h=0 不可见；实测像素定高修复）](cards/2026-07-rn-percent-height-virtualized-list-cell.md)
- [OverlayProvider 在 router 之上 → 浮层跨路由残留（幽灵弹层）；CR 给的修法是死代码（对照实验：share 面板同样漏 = 老病非回归）](cards/2026-07-loopit-overlay-above-router-ghost-panel.md)
- [Merge 双侧对同一链路平行演进(非超集) → 语义并集合并不选边；auto-merge 三静默坑：async 签名漂移拿到 Promise / 对侧删掉我方用例依赖的 mock / 生成文件跑生成器不手改](cards/2026-08-loopit-merge-parallel-evolution-semantic-union.md)
- [WebView renderProcessGone 两层都早退/吞事件 → 白屏僵尸页无自救入口（standalone 与 pooled 是两条独立路径必须各自接线；`?: return` 型早退 + Kotlin when 缺分支；清票≠还音频焦点）](cards/2026-07-webview-renderprocessgone-two-layer-zombie.md)
- [SmartCachedImage / cfImage 三连陷阱（transform 分层重复 / cacheKey 死代码 / prefetch 按 URL 建键）](cards/2026-05-loopit-cfimage-transform-cachekey-traps.md)
- [导入 Tracer SDK 触发 import 期副作用崩单测（惰性 require）](cards/2026-05-tracer-sdk-import-side-effect-jest.md)
- [Loopit share 游戏 bundle 抓取（S3 profile / 路径反推 / UUID 截断）](cards/2026-05-loopit-game-bundle-fetch-s3.md)
- [H5 getUserMedia 触发 WebView 权限弹窗 flicker → Activity 反复 pause/resume → 全局「冗余刷新」storm](cards/2026-06-loopit-webview-getusermedia-permission-loop.md)
- [相机/相册权限两套互不相通管线 + Picker 免权限（"Create 页弹框没生效"误判 / -1 vs -1004 诊断）](cards/2026-06-loopit-camera-gallery-permission-pipelines.md)
- [屏幕浮层导航探针的三个坑（iOS Alert 截断 / release 栈乱码 / `| tail` 缓冲）](cards/2026-06-loopit-misrouted-nav-onscreen-probe.md)
- [预览播放器「播完/暂停就释放音频场景」→ 焦点回交唤醒背景游戏（Android 瞬态焦点 / iOS notifyOthers）](cards/2026-06-loopit-preview-audio-focus-transient-handback.md)
- [iOS 录屏路由被钉到听筒：replayd 开麦 + session 互踢，修复=mixWithOthers（override 无效）](cards/2026-06-loopit-ios-replaykit-mic-route-receiver.md)
- [页面 audioSession.type='play-and-record' 触发 WebKit VideoChat（听筒+采集丢失），录制态用 ambient/playback](cards/2026-06-webkit-audiosession-play-and-record-videochat.md)
- [ReplayKit+WKWebView 录音三真相：appAudio 恒静音 / 成片 BGM=麦克风漏音 / 人声被声学淹没（终态 AEC+音频回传）](cards/2026-06-replaykit-wkwebview-audio-capture-truths.md)
- [Clerk Google One Tap 切环境登录失败：webClientId 构建期焊死，与 Clerk 实例 aud 不匹配（三方核对 + getter 修法）](cards/2026-06-loopit-clerk-onetap-env-clientid-mismatch.md)
- [「feature 不黑 / dev 不黑 / 合并才黑」iOS 游戏详情返回 HomeFeed 黑屏（overlay avoidance request 泄漏 + 合并 scope 错位，merge-only 语义冲突）](cards/2026-06-loopit-merge-only-ios-blackscreen-overlay-avoidance-leak.md)
- [MIUI 拦程序化开第三方无障碍 → auto-mobile 读不到层级，改用 uiautomator(UiAutomation)](cards/2026-06-miui-blocks-programmatic-a11y-use-uiautomator.md)
- [MIUI ProcessSceneCleaner 在 e2e 断言窗口杀后台 app → 状态机日志静默+新 pid 重启（先 grep SceneCleaner 再定级）](cards/2026-07-miui-scenecleaner-kills-backgrounded-e2e-app.md)
- [真机抓包遗留全局 http_proxy → 伪装成"WiFi 无互联网/dev server 连不上"（adb curl 测不出；先查 settings get global http_proxy）](cards/2026-07-android-global-http-proxy-leftover-breaks-everything.md)
- [从 instrumented 测试进程把 exported=false 的 Activity 前台化：BAL / exported / idle 三道坑（exported override + am start）](cards/2026-06-android-instrumented-activity-launch-bal-exported-idle.md)
- [RN 承载的 Android 原生 View：detach ≠ 销毁，onDetachedFromWindow 禁止清理（黑屏/头像全灭，同坑两踩）](cards/2026-07-rn-hosted-android-detach-is-not-destroy.md)
- [bash `$var` 紧跟多字节字符报 unbound（用 `${var}`）+ awk 处理 uiautomator dump 的 multibyte 崩（LC_ALL=C）](cards/2026-06-bash-var-multibyte-unbound-and-awk-uiautomator-lcall.md)
- [adb reverse --remove 不断已建立的 socket：要造真断连得 docker stop 服务端](cards/2026-06-adb-reverse-remove-not-break-established-socket.md)
- [adb shell 造 app-private fixture 两坑：printf 多行经双层 shell 截断成 2 字节 / run-as `sh -c` 相对路径栽在 cwd `/`（本地写文件+adb push；读删用 run-as 直连或绝对路径）](cards/2026-07-adb-shell-fixture-injection-traps.md)
- [陈旧 XMPP 会话/进程/daemon 堆积 → instrumented bootstrap 偶发崩越来越频（删旧建新）](cards/2026-06-stale-xmpp-sessions-flaky-instrumented-bootstrap.md)
- [IM 己端/对端判定按 id 空间分字段（历史=accountUserId/业务id，实时=imUserId/localpart），别"统一用 imUserId"（XMPP localpart==业务id 是巧合，跨空间比=RD-914 翻转）](cards/2026-06-loopit-im-direction-id-space-per-path.md)
- [iOS Fabric ShadowTree commit 饿死(attempts<1024)：真机大 commit 必中(120Hz 最易、60Hz 也中)、模拟器不复现；Debug=SIGABRT、Release=livelock 冻结烧 CPU(cpu_resource.ips 前兆)；修复=Info.plist ReactNativeReleaseLevel=experimental；注意旧分支缺 flag 会复发](cards/2026-07-loopit-ios-fabric-shadowtree-commit-starvation-1024.md)
- [补偿动作必须单调收敛：evict→refill 反馈边 + 孤儿 active 钉容量 = WebViewPool 活锁 27 次/秒（修过一次被 revert 回来；租约化 + 断反馈边双防线，铁律已入 AGENTS.md）](cards/2026-07-native-feed-eviction-refill-livelock.md)
- [迁移只搬「用」不搬「删」：RN 池编排死壳 4 个月后被当活路径设计方案 + 事故文档错误归因（迁移 DoD 必须含删除清单）](cards/2026-07-migration-remove-legacy-usage.md)
- [RN 嵌套同向水平 pager 手势分配不可 JS 仲裁：PanResponder capture 必输原生拦截 / scrollEnabled=false 摘除拦截链→横滑被 Touchable 吞成 tap；只能 pager-view/GH 原生层解（三组对照实验）](cards/2026-07-rn-nested-horizontal-pager-gesture-arbitration.md)

- [GMA Next-Gen SDK 两个反直觉点：复用 com.google.android.gms.ads 包名（92 个类）+ Kotlin 属性/函数无法从 javap 判别（isInitialized 是属性、isCustomClickGestureEnabled 是函数）](cards/2026-07-gma-nextgen-sdk-package-and-kotlin-accessor.md)
- [logcat 被 gralloc4/GPUAUX 刷屏（占 88%）→ grep 不到业务日志的假象；先跑 tag 直方图再怀疑代码，抓取一律带 --pid](cards/2026-08-logcat-noise-tags-drown-app-logs.md)
- [FeedLog.d/w 按 FLAG_DEBUGGABLE 门控，`.test` 包没这个位 → 抓不到日志也连不上 WebView CDP（先 dumpsys package | grep pkgFlags 验包，别验代码）](cards/2026-08-feedlog-debuggable-gate-test-package.md)
- [CDP /json/list 的 url 不可信：loadDataWithBaseURL 的 SDK WebView 一律显示 about:blank，名字最像的 sdk-core 恰恰是空壳；目标身份只能连上去问 location.href + innerWidth>0](cards/2026-08-cdp-json-list-url-unreliable.md)
- [RN 挂载队列在 Activity paused 时停派发、resume 首帧重放陈旧 prop：screenVisible 双真源致回前台多跑一轮 freeze/thaw（13/13 必现，与后台时长无关）](cards/2026-07-rn-mount-queue-replays-stale-prop-on-resume.md)
- [MIUI SmartPower 切后台 7 秒即 hibernation（进程冻结非被杀、不触发 onRenderProcessGone）——「后台时长」类 bug 复现起步就得 15 秒+](cards/2026-07-miui-smartpower-hibernation-7s.md)
- [诊断断言漏判一个 DEFER 条件 = 每次前后台必报 Error 数月：守卫必须与被观测方法的分支条件逐条对齐，修误报要分级不是加 skip](cards/2026-07-diagnostic-assertion-missing-defer-condition.md)
- [Sentry measurement 三连坑：0 是「秒开满分」不是缺失（误加 :>0 致 5 倍虚高）+ 自定义配额硬上限 10 静默丢弃 + span 相邻性偏差；判据=抓 raw event 看 key 在不在，别信 Discover 渲染的 0](cards/2026-07-sentry-measurement-zero-semantics-and-cap.md)

- [Android Credential Manager 起窗 338~1264ms 无 loading：AppState/ActivityLifecycle 测到的都是透明 HiddenActivity，账号选择器在 GMS 进程（正解=遮罩覆盖整个 collecting，附真机量法与 instrumentation 假阴性教训）](cards/2026-08-android-credential-manager-window-timing.md)
- [Android 双引擎控制面真机黑屏（bindCommandId 幽灵 HostStack 宿主 + 早到 prop 丢失 / onAttachedToWindow 未清 detached / 空 FrameLayout 缺 UI 壳 / 预加载同步回放抢跑）与“假绿”验收三连坑（未登录冷启日志 / 绕开真 View 壳 / 不截屏只看前 5 秒日志）](cards/2026-11-28-android-dual-engine-black-screen-and-false-green-verification.md)
- [设计阶段只画理想内核 + Happy Path → 纯状态机 100% 全绿仍爆 20 个跨层影子状态与五出口真问题（先删表/摘监听吞副作用、五出口漏收口、334 文件大 PR 超审查上限；沉淀四表闸门与 design-hardening-gate Skill）](cards/2026-12-design-happy-path-glue-shadow-state-five-exits.md)
- [Android Fabric 动态无障碍属性缺 `collapsable={false}` 触发运行期 Unflatten + Reanimated 同帧提交 → `RetryableMountingLayerException: Unable to find viewState` 拆毁 `ReactInstance` 露出 `#FF4180` 纯粉屏僵死（`CommerceHost.tsx:68`）](cards/2026-12-android-fabric-unflatten-reanimated-pink-screen-freeze.md)
- [2026-12-03] [ThinkData 指标归因先核原始时间线：`p_slide` 触发 `analyticsEventQueue` 满批 `await flush()` 阻塞 `p_exp` 3~4s 造假慢尾与 A/B 误判（先比 `#event_time - td_track_t` 与前置间隔，禁凭汇总表编机制）](cards/2026-12-03-analytics-flush-stalls-p-exp-and-ab-attribution-trap.md)
- [2026-12-03] [Git Worktree 打 Android `stagingRelease` 包两连坑（`node_modules` 整目录软链导致 `../modules/*` 越界炸 Metro / release 无视 `setprop` 走 Compass）+ MIUI 冷启 17.5s 与 NativeFeed 静音拖拽/后台超时边界](cards/2026-12-03-worktree-android-release-build-and-native-feed-boundaries.md)

## Playbooks

- [Fix Android Studio Node environment](playbooks/fix-android-studio-node.md)
- [Claude Code version management](playbooks/claude-code-version-management.md)
- [定位莫名跳转/误触发导航的来源（免 adb 屏幕浮层探针）](playbooks/diagnose-misrouted-navigation.md)
- [Clerk + Google One Tap 登录全流程与三方核对（11 步 + 降级熔断 + client id 一致性）](playbooks/clerk-google-onetap-login-flow.md)
- [miniagent 真机驱动「插桩测试进程」量代码覆盖率（Android · park-and-drive + jacocoConnectedReport）](playbooks/miniagent-android-device-coverage.md)
- [Loopit 身份/埋点竞态复现：统一 tag 三段式探针(门禁/取值源/出口) + devtools 造状态 + 起火灭火（探针 0 命中先查 ReactNativeJS 是否为 0）](playbooks/loopit-identity-race-repro.md)
- [手动复现 Android WebView 渲染进程崩溃（adb kill 无权限 / location.href 被禁 → 走 CDP Page.navigate + chrome://crash|kill 两分支）](playbooks/android-webview-renderer-crash-repro.md)
- [Android 真机手动探测循环（uiautomator dump→解析→tap + deeplink + run-as 拉库；与 mini-agent 分工=探路 vs 回归）](playbooks/android-manual-adb-probe-loop.md)
- [抓 native-feed 日志必须带全 4 个 tag（-Audio/-Pool/-PoolModule 漏一个就丢整条音频/池化线索）+ 持续落盘不靠 logcat -d](playbooks/native-feed-logcat-tags.md)
- [用 CDP 验尸 Android WebView（含第三方 SDK 自己创建的）：adb forward + localabstract 原理、六个子命令、Google 广告 adView 本质是 WebView 的证据链](playbooks/2026-08-android-webview-cdp.md)
- [新增「可观测值 / 不变量」前的自检四问（生产可达性 / 值域 / 不变量落点 / 事实来源）](playbooks/new-observable-value-selfcheck.md)
- [技术需求设计阶段「七律 + 四表闸门」与反假绿 SOP（乱序对称原子 / 单一真源 / 五出口+防假死 / Key 幂等锁票 / 物理闭环先缩后扩 / 反假绿 DoD）](playbooks/design-four-tables-anti-false-green.md)
- [Native ↔ Expo/RN 四条耦合通道（AppRegistry / Bundle / TurboModule+Fabric / 配置）与 Fabric 渲染管线第一性原理速查](playbooks/rn-expo-native-four-couplings-and-fabric.md)

## Tools

- [`tools/webview-cdp.mjs`](tools/webview-cdp.mjs) — 零依赖 CDP CLI（`list`/`dom`/`media`/`eval`/`shot`/`console`）。排查「WebView 里的东西不出来但 native 全绿」首选：`./webview-cdp.mjs media 0` 直接打出 `<video>.error.message`。配套 playbook 见上。

## Project Rollups

- [qiangge Agent 工具桥](projects/qiangge-agent-tool.md) — 四层架构、DSH 工具就绪握手、Codex MCP 审批、真实 Android/iOS 矩阵
- [Local machine](projects/local-machine.md)
- [lark-cli device-flow 授权经本地代理必挂](cards/lark-cli-device-flow-proxy-eof.md) — Clash 代理掐断 token 轮询致 device_code invalid；LARK_CLI_NO_PROXY=1 解；附敏感 scope 审批 + 智能体 sender 特征
- [mini-agent e2e runner：环境变量与 CLI 四连坑](cards/mini-agent-e2e-runner-env-and-cli-gotchas.md) — resolveAdbPath 需 ADB_PATH/ANDROID_HOME；Android 用 --package 非 --bundle；run≠agentic（浅验证陷阱）；MIUI keyevent 82 是最近任务
- [不变量只写在注释里 → 同一结构连发四个自造 bug](cards/2026-08-invariant-in-prose-not-in-types.md) — 自测 100 条全绿、外部审查抓 4 个（2×P1）；根因=不变量不在类型里 + 测了自己没测生产可达性 + 把注释当行为事实；含「压缩≠安全」与 jest 必须在仓库根跑
- [Android 端侧 A/B 性能实验：logcat filterspec 吞日志 + H5 画布吞翻页手势](cards/2026-08-android-perf-ab-driving-and-logcat-filterspec.md)
- [bash `$var` 后紧跟中文标点 → unbound variable](cards/2026-09-bash-variable-followed-by-cjk-punctuation.md)
- [Bob gherkin-mutator 脏运行不清干净 manifest → 差分假绿](cards/2026-09-gherkin-mutator-stale-clean-manifest.md) — merge 时 level 写死 hard，上次干净条目原样带回；门失败时剥 manifest 作防线
