# 分析与报告

## 先验证数据

有 Perfetto skill 时先读其 setup 和 querying 引用，复用 pinned trace_processor 与 warm session；跨 agent 环境若没有该 skill，则从官方工具/文档核实 trace_processor 版本与帮助，不硬编码本机插件 cache 路径。

读取 trace schema、stats/data loss、时间范围与来源覆盖；查 `process`、`thread`、`sched_slice`、`thread_state`、`slice`、`perf_sample` 等实际存在与列定义。FrameTimeline 表与 stdlib 因版本变化可能不同，查询前 `SELECT * FROM TABLE LIMIT 0`；优先使用已核实的 stdlib。将最终有效 SQL 存入报告，不只保存截图。

通过 trace 的 upid/utid 关联进程线程（PID/TID 会复用）。明确 Loopit 宿主、renderer、GPU、SurfaceFlinger 与目标 surface/layer。多 WebView/多 surface 不合并；一个显示帧含多个 surface 更新，不能直接加各层帧数。FrameTimeline 不覆盖目标 layer、SurfaceView 或版本不支持时写缺口；App 宿主 UI 帧率不自动代表游戏 surface 帧率。`dumpsys gfxinfo` 也不保证覆盖 WebView/GL 游戏最终呈现。

用场景 marker/动作回执限定窗口，只分析目标片段；排除 warmup、切场景与后台，但保留排除依据。CPU 指标使用 `SUM(sched dur)` 和实际窗口；一核 100% 与整机归一百分比需明确分母，进程多线程可以超过一核 100%。线程状态区分 Running（CPU 工作）、Runnable（等 CPU）、Sleeping/锁/Binder/futex 等；只看一张长 slice 不能确定 CPU-bound。

## 最小指标集合

| 指标 | 证据与口径 |
| --- | --- |
| 业务加载/可玩时间 | 若是加载场景，由明确动作→可玩画面/可玩标记计算；DOMContentLoaded/onload 不替代可玩 |
| 游戏画面帧 | 已归属 surface 的 FrameTimeline/呈现时间；p50/p95/p99/max、帧数、jank 数/占比及原因分类；注明去重键、缺帧/截断和目标帧预算 |
| rAF 间隔 | 只代表该上下文回调间隔；使用原始 intervals、最近秩分位数、样本量/visibility，不标成实际 FPS |
| CPU 进程/线程 | 目标窗口内 on-CPU ms、Runnable ms、相关等待与主要线程；记录整机负载/频率与温控可能性 |
| JS 栈热点 | profile 样本数、self/inclusive 样本、函数/脚本 URL/行列、调用路径；压缩脚本或未知符号如实注明 |
| 长任务与渲染阶段 | Long Tasks 支持状态、数/总时长；timeline 中 JS、GC、style/layout、paint/composite 的实际占用与可关联窗口 |
| 内存 | 若可用，JSHeapUsedSize/进程 RSS 等口径前后变化；一次增长不宣称内存泄漏，GC/重复进出场景另测 |

CPU profile 的 timeDeltas 是“当前采样距离前次采样”的微秒间隔，不是函数调用耗时。helper 默认报样本占比（分母包含 idle/GC 等）；不能把它直接称为进程 CPU 使用率、某方法逐次耗时或渲染帧预算。需要时间估计时声明重建与归属算法以及采样误差。

## 瓶颈判断

- **JS CPU/GC**：目标 profile 热点与长任务/游戏间隔异常重复共现；匹配 source map 找到业务循环、分配或算法，选择一个最小改动复测。
- **布局/绘制**：timeline 反复出现 style/layout/paint，核实是否由 JS 读写、DOM 规模或资源解码触发；canvas/WebGL 游戏未必有重 layout。
- **调度/桥接/原生等待**：系统 trace 给出 Running/Runnable/等待、binder/锁或桥接相关 slice；仅名称与时间接近只能作为候选，进一步采栈或加业务 trace 验证。
- **GPU/合成**：有 GPU busy/queue/fence 或已归属的 SurfaceFlinger 证据再下判断；“JS 不忙但掉帧”只能提出 GPU/提交/帧率限制等候选。实际 render scale/特效对照可帮助验证。
- **资源/网络**：加载阶段如有 Network/Resource Timing，区分下载、解码、编译和初始化；当前 helper 不采网络流水，缺证据时追加针对性采集，不凭 onload 时间猜网络慢。
- **温控/系统竞争**：频率下降与热状态、其他进程负载需一起观察；单次频率低不能证明降频。A/B 应平衡运行顺序与温度/充电状态。

Perfetto、CPU Profile、rAF 的窗口与时钟不同。没有经过验证的共同标记时，可报告“同一场景/重叠采集”的候选关系，不声称某一 JS 调用精确阻塞了某个系统呈现帧。需要逐帧归因时使用同源 Chrome trace 或建立并验证 clock sync，记录误差范围。

## 报告交付

在 run 目录生成 `report.md`，链接原始证据和有效查询。文件只在本地保存，不自动发布。

1. **结论与范围**：哪台设备/哪个包/游戏/场景/窗口，最重的已证实环节，置信度；明确手机与 headless。
2. **条件与覆盖**：构建/游戏/provider 版本，刷新率/目标FPS、缓存/温度、动作/随机条件、所有采集开关；进程/线程/target/layer 归属与证据，采集失败/不支持项。
3. **度量表**：每轮数值、单位、样本量、分母/边界/分位数方法、对应证据。无数据写 unavailable，不能写 0。
4. **瓶颈清单**：观察→具体轨道/ts/函数/脚本位置→可能机制→如何证伪→建议动作。相关性与因果性分开，不能直接相加重复收益。
5. **复测**：同设备、版本、场景/缓存/刷新率与动作；先无高开销采样验证体验，再抓诊断证据。逐轮比较中位数与波动，少量样本不宣称统计显著。
6. **清理与限制**：采集/转发/observer/browser 清理回执、仍运行的自有会话，真机/其他上下文未验证部分。

默认自动化摘要是初筛结果，不是完整瓶颈报告。若真实设备或目标暂不可用，可完成工具/配置验证并报告阻塞点；不能用模拟 profile、历史 trace 或 headless 的成功替代本次手机实测。
