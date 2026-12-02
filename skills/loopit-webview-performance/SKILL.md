---
name: loopit-webview-performance
description: 快速自动化度量 Loopit Android WebView 游戏的卡顿、帧耗时、CPU/线程与 JS 方法热点；结合 Perfetto 系统 trace、真机 CDP CPU Profile 和无头 Chrome/Playwright 复现，输出有证据的瓶颈及复测方案。适用于游戏加载慢、运行掉帧和性能对比，不替代功能验收或启动首页基线。
---

# Loopit WebView 游戏性能

目标是把可复现的卡顿缩小到进程、线程、调用栈或渲染阶段，并保留可复跑的原始证据。工具名为 **Perfetto**。

## 先固定度量对象

优先从用户上下文及当前设备获取：Android serial、实际包名/版本/构建、游戏 ID 与版本、WebView 内核/provider 版本、场景和动作、冷/热缓存、前台与可见状态、屏幕刷新率。缺游戏或动作时先完成能力检查，再请求最小缺失信息。不要把 Loopit 与 Loopit Test、系统 Chrome 与 App WebView 混用。

用独立 run 目录保存证据，产物与凭据不进 skill。默认从已打开、已稳定的游戏开始采集 15 秒；加载场景须在触发加载之前布置采集，另记录“触发→首个可玩画面”的业务边界。固定动作/随机种子与状态；优先一次预热、三次同条件观测。用户指定时长/次数优先；单次可定位热点，不能证明稳定收益。

只做性能观测时不改 App、不构建或安装诊断包。需要修改代码/构建时遵守目标仓库 AGENTS.md 与工作副本规则；使用现有 Loopit device harness/controller 执行动作并保留设备互斥，不启动第二个点击控制器。采集器仅作旁路证据源。

## 三条证据链

| 层级 | 采集方式 | 能回答 / 限制 |
| --- | --- | --- |
| Android 系统 | Perfetto sched、freq/idle、process stats、gfx/view、FrameTimeline | 主进程、WebView renderer/GPU 进程、主线程/RenderThread/CrRendererMain 的 CPU 与等待、系统层帧；FrameTimeline 需 Android 12+ 且实际 surface 有覆盖 |
| WebView JS/渲染 | 真机 CDP Profiler + Performance + rAF/Long Tasks；必要时独立 Chrome trace | JS 采样栈、脚本位置、长任务、布局/绘制/GC 候选；默认只覆盖选中 target 的主执行上下文，worker/OOPIF/Wasm 另核实 |
| 桌面复现 | Playwright 启动独立 headless Chromium/Chrome，使用同一 CDP 采集逻辑 | 快速迭代与 JS 热点交叉验证；不能代表手机 WebView 的 GPU、温控、桥接和最终呈现性能 |

**方法帧指调用栈帧，画面帧指渲染/呈现帧，两者分开报告。** 普通系统 trace 不自动包含所有 Java/native 方法。需要 native/ART 栈时使用 `linux.perf`/simpleperf 或 Android Studio 的合适采样方式，核对 profileable/debuggable、OS 与符号/JIT 支持；只把实际解出的栈列为证据。JS source map 和 native 符号须匹配这次构建；未符号化地址/压缩脚本位置保留原样，不能臆造函数名。

## 执行路径

1. **能力检查。** 读 [采集操作](references/capture.md)，运行 `scripts/android_probe.py probe`：核对包、PID、系统、provider、socket；输出中缺失命令/拒绝访问保留为 gap。App PID、renderer PID、GPU PID 不要求同名；从实际 ps、父子关系、trace 及 DevTools 信息确认归属，不能按所有 `sandboxed_process` 一网打尽。
2. **先抓轻量真机证据。** 使用官方 Perfetto `record_android_trace` 与本 skill 生成的配置抓系统轨道；同时或同条件单独抓 CDP CPU profile。`scripts/capture.mjs --mode android` 自动绑定已确认归属的 WebView socket、临时 ADB 转发、唯一 target，输出 profile、网页观测和采样热点摘要。看到 `capture-ready` 后才执行场景动作；系统 recorder 也要确认已经开始。禁止静默选择第一个 WebView 或重载已打开的游戏。
3. **有依据地加深。** JS 热点用 profile + 匹配 source map 定位；布局/绘制/GC 用独立 Chrome trace；Runnable 等待分析调度；GPU 怀疑用实际 GPU 轨道/计数器或降低分辨率/效果的受控对照验证。采集机制相互冲突、开销过高时拆成相同场景多轮，不无限叠加高频采样。headless 仅作为标明环境的辅助复现。
4. **分析并输出。** 读 [分析与报告](references/analysis.md)。若已安装 Perfetto skill，按其 setup/recording/querying 约定操作；未安装时使用官方 recorder 和可用 trace_processor，先核实版本/命令帮助与 schema。先检查采集覆盖、丢包和目标归属，再算指标。报告瓶颈证据、候选机制、置信度、仍缺什么、最小优化与同条件验证。
5. **收尾。** 停止本 run 的采集、detach，删除本 run 自有 adb forward，关闭自己启动的 headless browser。不能全局 kill traced/Chrome/App 或清除别人转发。失败保留 partial 证据、错误与清理结果；修正已知原因后开新 run，最多两次同类采集重试，再报告缺口。

## 度量纪律

- 分列系统呈现帧、游戏循环/rAF 间隔及目标 FPS；rAF 回调频率不是 GPU 完成或屏幕实际 FPS。游戏可主动锁 30fps；不能统一用 16.67ms 判坏帧。p50/p95/p99、最大值必须带单位、样本量、窗口和来源。
- CPU 时间与墙钟时间、采样 self 与 inclusive 时间分开；调用栈样本不是逐次调用计时。不要把嵌套 slice 或 inclusive 栈时间相加作为总耗时。
- 跨 Perfetto/CDP/宿主机时间轴，保留各自 clock domain。宿主机启动时间仅用于定位窗口；未经共同 marker/clock sync 与误差核验不做毫秒级逐帧关联。不直接拼接独立 trace 的时间戳。
- 调试、CPU 采样、rAF 注入、录屏都可能扰动结果；记录开启项并优先用无采样/少采样对照验证。隐藏/后台 target 的 rAF 节流数据不能当性能退化。
- 缺 CDP 调试入口时继续系统层分析并说明 JS 证据缺失。启用 WebView debugging/profileable 的诊断包须显式记录差异；不能把其结果包装成未修改生产包表现。

可调用示例：“用 $loopit-webview-performance 分析 Android 真机上这个游戏运行 15 秒的卡顿，找出最重线程和 JS 方法，给证据与复测方案。”
