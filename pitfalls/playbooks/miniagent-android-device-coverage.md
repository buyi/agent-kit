# Playbook: miniagent 真机驱动「插桩测试进程」量代码覆盖率（Android）

## When To Use

要在**真机**上用外部 agent（miniagent / Claude / 录好的脚本）驱动真实 UI，并量这段驱动覆盖到多少**原生模块代码行**时。典型：一个 expo/RN 原生库（如 `native-im`），想要"agent 跑用例 → 出 jacoco 覆盖率"，但又不想（或没法）驱动整包 live app。

核心思路：**不驱动 live 宿主 app**（会被 expo-updates 拉 bundle 失败卡住），而是用一个 androidTest「停泊夹具」把**库自己的插桩 Activity** 推到前台，agent 驱动它，`AndroidJUnitRunner` 退出时自动 dump connected `.ec`。

## Procedure

1. **插桩**：debug variant 开 `enableAndroidTestCoverage`（门控 `-PimCoverage`），jacoco 离线插桩库字节码。报告 task `jacocoConnectedReport` 读 `outputs/code_coverage/debugAndroidTest/connected/**/*.ec`。

2. **停泊夹具**（`src/androidTest`，纯 test-only）：
   - bootstrap（initialize → 建账号库 → seed demo 数据 → 连服务端）。
   - **撑住**：`while (!sentinelFile.exists() && now<deadline) Thread.sleep(500)` —— 故意不退出，把插桩进程钉在前台。
   - 打一行 logcat `PARKED`（agent 轮询它知道可以开点）。
   - 哨兵文件出现（外部 `adb shell touch …/files/<name>`）→ 返回 → runner 自动 dump `.ec`。
   - **不要**用 `ActivityScenario.launch` / `startActivitySync` 拉 Activity（见 card：它们等主线程 idle，实时页永不 idle → 超时）。

3. **外部拉起入口 Activity**：库 Activity 是 `exported=false` + 测试进程后台 → 进程内 `startActivity` 被 BAL 拦、`am start` 被 exported 拒。解法：**androidTest manifest 加 `exported=true`（`tools:replace="android:exported"`）override**，再外部 `am start -n <testpkg>/<activityFQCN>`（不受 BAL、不等 idle）。详见 card。

4. **agent 驱动**（引擎选 uiautomator，不是 auto-mobile）：MIUI 拦程序化开第三方无障碍 → auto-mobile 读不到层级 → 用 `uiautomator dump`（走 UiAutomation 特权通道）按 text/content-desc 找节点算中心点 `adb input tap`。详见 card。
   - **媒体气泡点不开查看器**：媒体气泡 uiautomator 无稳定 ImageView 节点、成功上传也常**渲染为黑**。退**屏幕下半部右侧**坐标候选点开 viewer：最新底部气泡 `750,1950`、较早气泡 `780,1100`（1080×2400 屏），点后用 `dumpsys activity activities | grep topResumedActivity` 校验前台切到 viewer Activity。
   - **发媒体后等上传落地再继续/放行**：否则放行杀进程时大文件（21MB 视频）上传中途被截断（消息出不来 / 看似崩溃）。等 logcat `s3_put_done status=200`。

5. **放行 + 出报告**：`adb shell touch` 哨兵 → 等 gradle 收尾 → `jacocoConnectedReport` → HTML/XML。

6. **删旧建新（每次必做）**：陈旧状态会让 bootstrap 偶发崩越来越频。跑前 `am force-stop <testpkg>`（关掉上轮残留的服务端会话）+ `gradlew --stop`（收旧 daemon）+ bootstrap 整体重试 5 次。详见 card。

7. **真上传需 live 鉴权 token**：业务媒体端点要 App 的 Clerk JWT（`getClerkJwtToken()`，纯 Kotlin 夹具铸不出）→ 从 instrumentation arg 注入（idiom 对齐 `-P…runnerArguments.imHost`）。取 token 用**本地不提交的临时 patch** 在 token 提交点打 `console.log` → `adb logcat -s ReactNativeJS | grep`，抓完即删、绝不 commit。token≈1h 过期，base-url 要和 app 环境对齐。

## Verification

- `jacocoConnectedReport` `BUILD SUCCESSFUL` + XML counter 行覆盖非零。
- 驱动后 `topResumedActivity` 切到 viewer Activity = 查看器真打开了。
- 跑完确认共享服务端（如 docker MongooseIM）已恢复 `Up`、没留烂摊子。

## Notes

- 实测落点（小米 M2104K10AC/MIUI Android13、native-im）：无 token 47% → +token 媒体真上传 48% → +查看器 **52% 行**（`ui/media` 0→81%、`infra/video` 25→64%）。
- Scope A 天花板（这条路达不到）：`bridge`（夹具直调 Kotlin、绕过 JS 桥）、`dto`（需更多后端响应种类）、接收（需活 peer）、重启持久化（与停泊模型冲突）——交 L2 instrumented / 驱动 live 宿主 app（Scope B）。
- 相关 cards：MIUI-a11y、instrumented-activity-launch、bash-multibyte+awk、adb-reverse-socket、stale-sessions-cleanup。
