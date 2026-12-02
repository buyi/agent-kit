# macOS 存储分类与处理依据

这些路径是调查入口，实际存在、大小、用途和授权需本轮重查。

## 应用、安装包与应用数据

| 对象 | 核查内容 | 处理方式 |
|---|---|---|
| `/Applications/*.app` | Info.plist 名称、Bundle ID、版本及进程实际可执行路径 | 名称不足以判断身份；本机 ChatGPT.app 曾实际运行 Codex。按授权卸载应用，个人数据另定范围 |
| DMG/ZIP/PKG、updater 目录 | 包内版本与已安装版本、签名时间、是否重复、挂载情况 | 新待安装更新、工程发行包、聊天附件不能因扩展名就当旧安装包 |
| 挂载 DMG | `hdiutil info -plist`、卷上打开文件、应用运行路径 | 直接从镜像运行的应用仍依赖它；Applications 有副本也不能证明镜像闲置。确认无人使用后正常 detach，不强制卸载 |
| 网页缓存 | Cache、Code Cache、GPUCache 等子目录与进程占用 | 退出相关应用后按范围处理；退出会中断工作时先解决使用状态与用户意图 |
| Application Support、Containers | 账户、聊天、配置、附件、模型、缓存的具体子目录 | 微信/飞书数据、编辑器 User/workspaceStorage、Alma/Codex 状态不整体当缓存；Spotlight 无最后使用时间不代表没用 |

卸载后检查已知启动项和 CLI 符号链接，不顺带清无关数据。权限预检和实际系统调用可能不同；记录实际结果。极小的失效链接残留不能表述成整个应用卸载失败。

## 开发依赖、产物与工作副本

- npm、pnpm、uv、pip：核对当前版本及 CLI 缓存目录/清理命令。不同版本的 store 位置可能不同；`_npx`、venv、浏览器运行时可能是当前工具的执行环境。
- `node_modules`、Pods、Gradle caches、Rust target、Xcode Build：确认项目、依赖清单、源码和使用进程。必要时检查 `git ls-files` 与 `git check-ignore`；被忽略不等于没有独有文件。
- Xcode DerivedData：源 workspace 是否存在仅是一条线索。分开 Build、SourcePackages、Logs/Test、Archives；旧 `.xcresult` 仍是测试证据。`upload-symbols` 长期存在时，观察 CPU、网络、进程与任务状态，不能只按时长杀掉。
- 源码索引：闲置副本中的 CodeGraph 等生成数据库可重建，保留源码与索引配置；避开当前在用的索引。
- Git 副本：本地 remote-tracking ref 可能过期。声称“已 push”需从真实远端 ref 或连接器核对 SHA；分支同名不等于工作区改动已提交。检查 stash、ignored 独有文件、未提交/未跟踪内容及任务最终输出。
- 不删除分支、stash 或主仓。普通副本用 Git 管理命令回收，Codex 副本按所属聊天回收。不能从“下周再搞”推导出归档、改分支或安排定时删除。

## 模拟器、SDK 与设备支持

- Android：查看 `avdmanager list avd`、配置、启动迹象、运行的 emulator 和任务实际使用设备；用 `avdmanager delete avd -n <准确名称>` 回收确认不需要的设备。
- iOS：查看 `xcrun simctl list devices --json` 和 booted 状态；用 `simctl delete <准确 UDID>` 回收。设备数据和共享 runtime 分开统计，不因版本较旧就删当前构建所需 runtime。
- 用户要求每边留 1–2 个时，按用途和实际使用选择；结束前再列设备，避免误删其它任务新建的 QA 设备。
- NDK/SDK：从项目版本配置、构建脚本和当前任务核实依赖，也检查非主工程；安装日期或版本新旧不足以决定保留哪个。
- iOS DeviceSupport、DeveloperDiskImages 可能是当前真机调试资源，需结合型号与系统版本判断。

## Movies、Documents、临时数据

- Movies：列大文件和编辑器子目录；ffprobe 读时长/分辨率，必要时 ffmpeg 只提取少量缩略图。成片、原素材、草稿与 Cache 分开说明，不因画质高或年代久就删个人作品。
- Documents：可能包含真实 Git 工程、研究报告、应用生成的副本。核对源码和未提交内容，可以先清可重建目录，不为回收整个父目录牺牲源码。
- `/private/tmp`：逐目录判断，可能含唯一源码、活跃任务、测试证据、APK、数据库和恢复材料。“tmp”不保证内容能重建。
- DuckDB/SQLite：只读查看表结构，核对每张派生表的生成脚本和输入。原始 JSONL/GZ、SQL、脚本、依赖版本与交付都存在时，才把中间库列为可重建目标。保存重建说明，核对输入前后哈希；不必再完整生成一份同量数据库。
- 用户明确授权删除旧结果时按范围执行；仅说“没用就删”而仍有唯一证据时，保留并说明具体内容。备份到审计目录也占空间，应计入净回收量。

## 会话历史与持续增长

- `~/.codex` 有 sessions、archived_sessions、聊天数据库、visualizations、插件、运行包、worktree-recovery 等。恢复副本可能保存唯一的未提交内容，不整体称为缓存。
- `~/.config/superpowers/conversation-archive` 和 `conversation-index` 曾用于 Episodic Memory：会话副本与 SQLite 向量检索索引。依据当前安装插件的 README、路径配置、hooks 和启用状态验证用途。
- 索引可由归档重建，旧归档不一定还有原件。只清数据但保留同步 hook 可能再次增长；用户问用途不等于要求禁用插件或删除历史。
- 日志：测量增长区间、写入进程、错误模式与轮转设置。删除打开的文件未必立刻释放空间；按授权解决写入来源或正常轮转，不盲目循环删除。只读必要片段，避免输出敏感内容。
- APFS VM/swap、系统快照与受保护资源不当普通缓存手动清空。先报告来源；关闭闲置应用或重启后的回收量需再测，不承诺固定释放量。

## 卸载后台工具

用户要求“彻底清除”时，核对进程、launchd/登录项、包管理器安装、配置、日志与独立工作目录。先停止重新写入或自动启动，再清已授权文件并复查。工作目录可能包含项目、PDF、未提交文件，只有授权确实覆盖它们时才一起删除。某工具的一次彻底卸载决定不能推广到其它应用。
