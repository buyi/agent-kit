# 采集操作

## 准备与依赖

设置本轮路径；`PERF_SKILL` 是本 skill 的实际位置，`RUN` 是新建的私有证据目录，不能放在 skill 源码目录下。依赖可复用独立 tools 目录，不要求全局安装。

```sh
PERF_SKILL=/Users/buyi/yongyue/skill/shared-skills/loopit-webview-performance
RUN=$(mktemp -d /tmp/loopit-webview-perf.XXXXXX)
TOOLS="$RUN/tools"
mkdir -p "$TOOLS"
npm install --prefix "$TOOLS" playwright ws
export LOOPIT_PERF_NODE_DIR="$TOOLS"
```

Node 20+、Python 3、ADB。Android CDP 仅需 `ws`；headless 需 `playwright` 和其 Chromium（`"$TOOLS/node_modules/.bin/playwright" install chromium`），或用 `--chrome` 指向已安装的 Chrome。保留 package-lock 与版本。不要在用户浏览器 profile 中启动 headless。

用户请求真实度量才连接设备。先 `adb devices -l` 选择显式 serial，确认现有 controller/设备租约不冲突；本 skill 的旁路采集不代替设备互斥。关闭同一 target 上的 DevTools/其他 profiler，确认本轮独占采样和 Chrome tracing 后再采集，避免停止他人的 profile。

## Android 能力检查

```sh
python3 "$PERF_SKILL/scripts/android_probe.py" probe \
  --serial "$SERIAL" --package "$PACKAGE" --out "$RUN/preflight.json"
```

`SERIAL`、`PACKAGE` 来自本轮实际目标，不硬编码猜包。输出包括安装包配置（检查 version、flags/profileable）、ps、WebView provider、温控/电量/display 与 Unix socket 回执。某些 ROM 不支持该 ps 列或限制 `/proc/net/unix`：查看错误，选该平台支持的等价命令，手工核验归属；不把“没有查到”写成“不存在”。检查前台界面与有效游戏版本需现有设备 controller 提供，probe 不做截图、不证明登录/游戏正确。

标准 `webview_devtools_remote_<PID>` 的 PID 是宿主进程，**不是 renderer PID**。先与目标包的运行 PID 核对。自定义内核（如非系统 WebView）的 socket 命名与调试能力可能不同；本脚本只自动接受标准且已归属的 socket。不得转发所有 socket 后随意抓取，先核实该内核调试接口，必要时适配 collector。

若游戏还未打开/未启用 WebView debugging，可能无 socket。由 owning controller 按用户场景打开游戏后重查；仍无则继续 Perfetto，并将 JS CPU 栈标为不可采。ADB 无法绕过 App 的 WebView 调试开关；不自动开启生产包调试、不 adb root、不修改系统设置。若需要诊断包，单独记录 debugging/profileable/源码/OTA 差异。

## Perfetto 系统采集

优先复用已安装 Perfetto skill 提供的 recorder 工作流。否则从官方源码获取 helper 到本轮 tools 目录，记录来源/版本，不从随机镜像下载。

```sh
curl --fail --location https://raw.githubusercontent.com/google/perfetto/main/tools/record_android_trace \
  --output "$TOOLS/record_android_trace"
python3 "$TOOLS/record_android_trace" --help
python3 "$PERF_SKILL/scripts/android_probe.py" config \
  --package "$PACKAGE" --seconds 15 --out "$RUN/system.pftxt"
python3 "$TOOLS/record_android_trace" --serial "$SERIAL" \
  -c "$RUN/system.pftxt" -o "$RUN/system.perfetto-trace"
```

运行 recorder 时使用宿主工具的非阻塞 session；等它报告采集已开始后，再在窗口内由同一个设备 controller 执行场景。仅“进程已启动”不代表所有 data source 已就绪。保存 recorder stdout/stderr 和动作起止回执。默认不加系统级录屏，必要时另轮采集并注明开销。

配置 64MiB/15秒：sched、wakeup、freq/idle、gfx/view/input、process stats、FrameTimeline。旧系统/厂商不支持的来源可能空，不因有 trace 文件就认定全量采集成功。空轨道查看 data source、recorder 错误、Perfetto stats；如需降级，保留原配置和新 run。

方法采样可按已确认的进程 cmdline，额外生成：

```sh
python3 "$PERF_SKILL/scripts/android_probe.py" config \
  --package "$PACKAGE" --seconds 15 --sample-cmdline "$PACKAGE" \
  --out "$RUN/system-stacks.pftxt"
```

多个 `--sample-cmdline` 可包含已验证的 renderer/GPU cmdline（不是猜测的包名前缀）。实际是否获准取决于目标 UID/进程的 profileability、系统 perf 权限及内核；宿主可采不保证 sandbox renderer 可采。100Hz 栈不是完整方法追踪；ART/JIT/内联与 native 符号不一定可还原。先验证 `perf_sample` 与栈覆盖，必要时单独用官方 `cpu_profile`、simpleperf/Android Studio 并说明环境差异。

## 真机 CDP

在已打开的正确游戏上采集稳定运行窗口：

```sh
node "$PERF_SKILL/scripts/capture.mjs" --mode android \
  --serial "$SERIAL" --package "$PACKAGE" --seconds 15 --out "$RUN/cdp"
```

采集器重新检查包与 PID，以 `adb -s SERIAL forward tcp:0 localabstract:SOCKET` 分配独有端口，读取 `/json/list`，直连选中 target 的 `webSocketDebuggerUrl`（不依赖 WebView 提供 browser 级 endpoint）。finally 仅移除此 forward 并 detach，不调用 Browser.close、Page.close 或 App force-stop。

若有多个合法宿主 socket，加 `--socket webview_devtools_remote_PID`。若一个 socket 下有多个 page，查看私有 `targets.json` 后用 `--target-id ID` 或 `--url-match UNIQUE_TEXT` 开新 run；仍须唯一，不自动取第一个。目标 ID、socket、PID 可能随加载/重启改变，不长期缓存。仅有 URL 匹配不能证明游戏身份；同时核对 controller 画面和游戏 ID。

看到 `capture-ready` 后执行动作。默认采集 Profiler（1000µs 采样）、Performance 前后快照、当前主上下文 rAF/Long Tasks，输出：

- `capture.json`：状态、模式、目标、时钟说明、gaps、cleanup；`collected` 仅表示产物收齐，不是性能通过。
- `device.json`、`targets.json`：设备和 target 选择依据。
- `cpu.cpuprofile`：可在 DevTools Performance/JS profiler 中导入的采样调用树。
- `web-observations.json`：原始 rAF 间隔、Long Tasks、visibility、网页时钟窗口。
- `metrics-before.json`、`metrics-after.json`：可用时的累计计数/耗时。比较差值，不将两份累计值相加；先确认名称/单位与该 WebView 版本定义。
- `summary.json`：rAF p50/p95/p99/max、JS self/inclusive 样本热点、长任务总量。特殊 `(idle)/(program)/(garbage collector)` 节点保留，不能当业务方法。

当前 helper 采集**稳定运行**，不自动导航/触发动作，不覆盖首屏加载过程；Android 页面导航销毁上下文会使该 run 失败，须保留并按加载场景适配跨导航采集。worker、跨进程 iframe 与 OffscreenCanvas 需要独立 CDP target/session；不能从主上下文 profile 排除这些瓶颈。Wasm 需引擎/符号支持，未解析处保留为 gap。

加 `--trace` 可抓 Chrome timeline（JS、layout/paint、GC 等，具体以轨道为准），生成 `chrome-trace.json`。trace 开销与系统 tracing 的兼容性取决于内核；推荐作为同条件的独立诊断轮，出现 tracing already started 不停止别人会话。无需一开始就启用所有 disabled-by-default 类别。

普通退出/命令失败会尝试清理；断线无法保证远端及时解除 observer，observer 有本地超时保险。强杀/拔线后检查 `capture.json` 及 `adb forward --list`，仅按 serial+本 run 端口移除残留；不要 `forward --remove-all`。残留 profiler 随 session 断开由内核处理，不能靠 kill App 清场冒充成功。

## Headless Playwright

```sh
node "$PERF_SKILL/scripts/capture.mjs" --mode headless \
  --url "$GAME_URL" --warmup 2 --seconds 15 --out "$RUN/headless"
```

它创建独立临时 context，390×844 viewport，保留默认 GPU 行为，不加 `--disable-gpu`/后台节流修改。默认 Chromium 与可选 `--chrome PATH` 要记录版本。viewport 并不模拟 Android GPU/CPU；不能复制 App cookie/token 来绕过登录，使用正常获授权的测试登录流程。若需自动开始/操作游戏，在受控 Playwright 场景脚本里复用相同采集原语和动作，明确 warmup/观测窗口；单纯打开页面不等于已进入游戏。

## 官方资料

- [Perfetto Android recorder](https://perfetto.dev/docs/quickstart/android-tracing)
- [CPU profiler 配置源码](https://github.com/google/perfetto/blob/main/protos/perfetto/config/profiling/perf_event_config.proto)
- [FrameTimeline](https://perfetto.dev/docs/data-sources/frametimeline)
- [WebView 远程调试](https://developer.chrome.com/docs/devtools/remote-debugging/webviews/)
- [CDP 协议定义：Profiler/Runtime](https://github.com/ChromeDevTools/devtools-protocol/blob/master/json/js_protocol.json) 与 [Tracing/Performance](https://github.com/ChromeDevTools/devtools-protocol/blob/master/json/browser_protocol.json)
- [Playwright CDP](https://playwright.dev/docs/api/class-browsertype#browser-type-connect-over-cdp)
