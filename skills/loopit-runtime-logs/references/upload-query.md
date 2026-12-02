# 上传与查询

## 手动上传 runtime / local

1. 核对新客户端版本、App Info 实际 API host、匿名/登录态。Test 包名不代表测试 API。
   环境切换可能清除登录态，遵守本次操作范围。
2. 取 App 自己的 DID：优先近期目标 App feature 请求的 x-device-id；可控模拟器也可
   只读 App 的 track_device_id 与备份并核对一致。不能用 ADB serial、模拟器 UDID、
   shell android_id、数数 distinct_id 替代。UID 是已确认业务 Account.snapshot.accountId /
   profile.user_id，不是 authUserId。
3. 已获授权时，在 GrowthBook 原 JSON 中追加去重目标 DID 或 UID，保留其他名单/预算/开关。
   发布前复核并发改动，发布后核对 Live 与消费 API，再确认 App 收到新鲜许可。
   不使用本地 override 冒充远端验收。已有 GROWTHBOOK_API_KEY 且真机 wire 健康时，可用
   后台 CLI devices / configure-devices 预览，授权范围内再 configure-devices --apply。
   helper 仅识别新鲜真机 wire，不能把模拟器持久化 DID 伪装成捕获结果。
4. App 回前台刷新配置，核对 runtime ready、上传资格有效。local 只在需要自由正文时
   独立开启，复现后停止以控制开销；runtime 不需要为单个案例重新开启全局自动上传。
5. 查看分段后显式点选一个文件上传，保持前台等结果。不连续点多份；错误按固定诊断码
   排查许可/网络/限流，不反复重试或放宽校验。用户指定保留名单时保留，不擅自删除。
6. 保存字符串 upload_id、类别、时间和截图，按下节核对索引和日志。

协议：POST /api/v1/client-logs/uploads 申请凭证 → 客户端直传 S3 gzip → 2xx 成功。
runtime/local 共用槽位与协议，类别不同；手动 trigger=feedback、task_id 为空。允许匿名，
不能为诊断强迫登录；有票据遵守身份作用域。不调用虚构 complete 接口，不混用 Loopit
上传 API 与本机 Logan 查询 API。尺寸、网络、重试预算以客户端合同为准，不写脚本绕过。

## 下载/查询已上报日志

先 GET /loopit/agent 发现能力并读 OpenAPI。以下在 Logan/Server 中执行，尖括号先替换。
其他端点使用已核实私网配置，不暴露公网。

```sh
python3 tools/loopit_agent.py discover
python3 tools/loopit_agent.py sync --date <S3-UTC日期>
python3 tools/loopit_agent.py uploads --device-id <App-DID> --date <S3-UTC日期> --category runtime --limit 50
python3 tools/loopit_agent.py logs --upload-id <字符串upload_id> --limit 50
python3 tools/loopit_agent.py logs --device-id <App-DID> --date <日志UTC日期> --category local --level error --limit 50
```

HTTP 等价入口：

- POST /loopit/agent/v1/sync?date=YYYY-MM-DD，带 X-Logan-Local: 1。
- GET /loopit/agent/v1/uploads：device_id / upload_id / date / category / platform / limit / cursor。
- GET /loopit/agent/v1/logs：需 device_id 或 upload_id；另支持 level/module/keyword，
  date 或 from_ms、to_ms。curl 使用 --get --data-urlencode，不手拼未编码参数。

sync 只读 S3、写本地索引。逐页跟随 next_cursor 至 scan_complete=true，检查
page_ingestion_ok 和逐对象状态；HTTP 200 不等于全部成功。
uploads/logs 跟随 pagination.next_cursor，其余条件不变。upload_id/task_id/log_id 保留
字符串，不能转 JS Number；task_id 为本地索引号。header/log 已是对象，不二次解析 content。
sync/uploads 的 date 是 S3 UTC 分区日；logs 的 date 是日志 UTC 日。
跨段数值窗口 [from_ms,to_ms) 最多 7 天，不与 date 同用；设备查询未给时间默认当天 UTC。
查不到先核对时间、类别、分页、sync 与是否上传，不能得出“手机没错误”。新导入对象
需另起查询，不会进入旧游标冻结快照。

## 只提供 UID 时

截至 2026-10-22 的 Agent API v1 没有 uid/user_id 参数，CLI 没有 --uid。
runtime_logs_v1.user_ids 是上传资格名单，**不是后台 UID 查询索引**。
先用本次授权、可审计的账号设备记录/服务端上传元数据/目标 App 登录状态建立
业务 UID→DID 或 upload_id 映射，限定问题时段。一人多设备逐台查询；换号按会话/时间隔离。
客户端 claimed_distinct_id/header 不能单独证明认证归属。
映射不存在时明确缺口，不能猜 DID 或造 UID endpoint。用户要求直接 UID 查询时，
应单独实现服务端合同与身份索引；skill 本身不能补出接口。

## 环境陷阱

- iOS 模拟器依赖 Keychain。CODE_SIGNING_ALLOWED=NO 曾导致 SecItemCopyMatching (-34018)，
  身份恢复和日志初始化失败；同源码用模拟器 ad-hoc 签名
  CODE_SIGNING_ALLOWED=YES CODE_SIGN_IDENTITY=- 重建后恢复。检查 entitlements，
  不改业务逻辑绕过 Keychain；安装成功不代表启动成功。
- Android 仅删 http_proxy 可能残留 global 派生 host/port；只修复明确属于本次目标的
  测试代理残留，不修改其他设备/Mac 网络。
- 浏览器编辑失败或保存草稿不能视作发布成功，读 Live 与消费端确认。
- 控制、抓包、原生日志是独立通道；能点击不代表 WireGuard 有新流量。
