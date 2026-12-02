# 真机操作与 Logan 验证陷阱

来源是 Loopit Android/iOS 日志联调中的实测。按任务选择相关分支；历史设备、端口、
版本和名单不是下一轮默认值。以下不要求重新安装工具或重跑已验证过的全部流程。

## 直接操作 iPhone，先分开三个通道

设备在线、界面控制、日志采集是不同事实。`devicectl` 列出设备或安装成功，不代表
手机保持解锁，也不代表 iPhone 镜像或 syslog 可用。镜像提示锁定时先查真机当前状态，
不要连续让用户解锁而始终使用失效的镜像通道。

- 优先使用已安装的 iphone-use/PUA 工具；发现当前工具与其实际安装文档，再复用现有
  WDA、USB 转发和状态目录。没有 MCP 绑定时，按该安装的 `references/tool-fallback.md`
  使用同一 Runtime 调用，不另起裸 WDA 会话绕过操作锁，不默认重装插件。
- 本次可用过的入口形态为 `python3 <iphone-use>/server/iphone_use.py --url <回环URL> --doctor`
  和 `--ready`。该 CLI 的 `--ready` 可能恢复自己拥有的服务；只读/禁止重启任务需走当前
  API 支持的诊断模式。先查当前 `--help`，不要照搬本次 `/tmp` 源码、PID 或转发端口。
- READY 要核对设备、session、解锁、前台和 viewport；重连后重新核对，不能用旧 session
  或默认模拟器的截图验收。控制进程、USB forward 和产品 App 是三个不同进程。
- 坐标采用 iPhone points；截图像素乘 `image.pixel_to_point`，不能直接传原图像素或
  Mac 窗口坐标。切页/旋转/用户接管后用新画面定位。普通导航可继续，上传/提交结果要核对。
- XCTest / WDA 超时先读状态与现有结果，恢复通道后再决策。上传、切环境等动作可能已
  生效，不能因控制调用超时而重放。锁屏密码、Face ID 等由用户完成，不采集凭据。

如果 syslog 不可用，保存具体失败与缺口；可用 App stdout/stderr、本地诊断文件、
截图继续局部验证。只看到 capture start/stop 标记不能证明收到了 OSLog 正文。
不能将一条 console/`OS:` 记录描述成“完整 iOS 系统抓包/系统日志已验收”。

## Apple 开发者验证与业务抓包隧道分开处理

已安装但系统拒绝启动，先区分签名、描述文件设备名单、开发者模式、开发者验证网络。
核对签名有效、设备在 profile、有效期和错误详情后再判断；同证书旧包可运行也不能证明
新包本次已通过在线验证。详见 `eas-ios-internal-install` 的已安装启动排障。

本次在已有合法签名/设备登记的条件下，曾通过临时切到设备已有的 Clash/FlClash 类
正常联网路径，完成 Apple 开发者验证后成功启动。`ppq.apple.com` 可作为该次诊断线索，
不是所有系统/错误的唯一依赖。不替换证书、绕过平台验证或盲目重打包。
若需改 VPN，记录原状态；需要用户完成的系统信任/认证交给用户。
用户口称的 flash/FlClash 不一定是实际应用名：2026-10-22 设备实际为 Clash Mi，
应用内开关未连接，改在「设置 → VPN」选中 Clash Mi、打开 VPN状态并确认已连接后，
保持网络，首次启动仍失败，约五分钟后再次启动成功。没有重签、重装或手动信任；
设备管理页也没有开发者信任条目。按实际状态定位，不把这个间隔写成固定等待要求。
完整操作与证据边界见 [安装排障技能](../../eas-ios-internal-install/SKILL.md#已安装但无法启动不要一律重打包)。

完成 Apple 验证后恢复本次平台的 WireGuard 测试隧道，再触发无副作用的业务请求，
以正确 panel 上的**新时间戳、实际 API host 和响应**确认抓包恢复。设备显示 VPN 图标、
用户回复“已连接”或其他设备有流量，都不够证明目标平台链路恢复。
单个 App 会话不要同时假设 Clash 与 WireGuard 都在承接同一业务流量。

## 环境与接口：名称不是证据

Test App 可切正式 API；测试签发接口返回 404 与正式接口可用是两个结论。
记录每个请求的实际 host/path、平台、时间和当时登录状态；不输出 Authorization/Cookie。

| 已有证据 | 可以下的结论 | 不能推出 |
| --- | --- | --- |
| `/api/v1/feature/anonymous_results` 返回目标 JSON | 正式/测试 host 的匿名消费值已核对 | 登录后 `/feature/results` 同值，或 App 已使用该值 |
| 目标 App 的 `/api/v1/feature/results` 请求成功 | 该设备该次登录后消费链路可用 | 匿名链路或其他平台也相同 |
| HTTP 200 | 传输成功 | 业务 envelope 成功、名单命中或日志已上传 |
| 上传签发成功 | 获得本次上传许可 | S3 PUT、后台入库或手机采集都成功 |

切 API 环境可能清登录态并重启 App。优先核对用户是否已切好及现有授权；切后以新请求
复核，不反复重置登录态，不为诊断擅自清 App 数据。

## runtime_logs_v1：远端名单、实际采集与回传分别证明

- 先检查 Compass 本地 override。本次 Android 旧 `{"enabled":true}` override 曾遮住
  远端 schema 2 JSON；使用已授权的单 feature Reset 后重新拉取，不清全量 App 数据。
- schema 2 JSON 在 `device_ids` / 已验证业务 `user_ids` 任一命中后，仍需新鲜配置和
  `collection.enabled` 许可；`upload.enabled`、错误/崩溃策略另行控制回传。
  不以旧 schema 的 `.enabled` 推断当前状态，不用“名单已发布”代替 App 采集状态。
- DID 从目标 App 正式 feature 请求中的 `x-device-id` 取值；不混用 distinct_id、UID、
  Android shell android_id、ADB serial、iOS UDID 或历史 S3 header。
- 可复用 Logan 仓库 `Logan/Server/tools/loopit_agent.py devices` 和
  `configure-devices`（预览）/ `configure-devices --apply`。从实际 checkout 发现路径；
  先读仓库 `README.ops.md` 与 agent guide，确认两端新鲜观察、歧义处理和追加语义。
  `already_configured` 仅表明消费值已包含设备；没有实际新增发布就不声称发布了新 revision。
- 新增设备使用已有受控的 GrowthBook key 环境；只追加/去重名单，保留他人设备、
  user_ids 和策略。不把会话设备/DID 硬编码进 skill，不记录写 key。
- 测试清理遵守本次目标：临时名单恢复原值；用户已要求固定保留的设备继续保留。
  不因通用“测试后清空”习惯撤掉用户配置，也不把下一轮旧名单当当前设备发现。

## 上传闭环：用同一个 upload_id 串联

1. **设备源文件**：记录实际段、大小/哈希、采集停止/仍在运行的状态，按协议计算可比较
   的规范化记录。runtime v1 与 local v2 的字段/正文策略不同，不直接比较原始字节。
2. **授权与上传**：核对真实 host 的签发、业务结果和 App 上传状态。抓包过滤器可能不保留
   S3 PUT；应报告该缺口，并以同一对象的受限 S3 List/Get 核对接收，不扩大采集签名请求头。
3. **对象与后台**：核对 object key 的 UTC 分区、upload_id、压缩大小、SHA256、header、
   分类/平台、记录数和规范化内容，再同步 Logan；遍历所有页，而非只看第一页/列表标题。
4. **副作用**：上传后核对源文件是否按合同保留、临时导出是否清理、采集开关是否符合
   预期。App Toast、对象存在、后台显示三者各自有证据；不能以其中一个代替全部。

自动回传需使用实际错误触发并核对错误窗口，而非手动上传证明。崩溃恢复、切号交错、
每日上限、离线重试与长时间高压稳定性分别验收；一次成功上传不能证明这些性质。
后台 health 只证明 HTTP handler；索引查询和 S3 同步另查。具体运维以 Logan 仓库
`Logan/Server/README.ops.md` 为准，不在 skill 中复制另一份部署步骤。
