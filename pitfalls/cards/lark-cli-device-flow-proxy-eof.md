# lark-cli device-flow 授权经本地代理必挂（EOF → device_code invalid）

- **日期**: 2026-07-08
- **环境**: macOS, lark-cli 1.0.14, Clash 类本地代理 `HTTPS_PROXY=http://127.0.0.1:7897`
- **症状**: `lark-cli auth login` 打开授权页后，用户点了授权仍报
  `authorization failed: The device_code is invalid. Please restart the device authorization flow.`
  连续多次「链接已失效」。日志里可见前兆：
  `[WARN] device-flow: poll network error: Post "https://open.feishu.cn/open-apis/authen/v2/oauth/token": EOF`
- **根因**: 本地代理掐断了 device-flow 的 token 轮询长连接，CLI 轮询失败后 flow 作废，用户侧看到的就是「链接失效」。
- **修复**: 加 `LARK_CLI_NO_PROXY=1` 再跑 auth login，一次成功。
  ```bash
  LARK_CLI_NO_PROXY=1 lark-cli auth login --scope "..."
  ```
- **验证**: 2026-07-08 20:0x 授权成功日志 `device-flow: token obtained successfully`，scopes 全部授予。
- **预防**: 所有封装 lark-cli 的脚本顶部直接 `export LARK_CLI_NO_PROXY=1`（已写入 wubage-review-loop/scripts/wubage.sh）。
- **附带经验**:
  1. `im:message.send_as_user` / `search:message` / `im:chat:create_by_user` 是需要企业管理员审批的敏感 scope，授权页勾了也会显示「未授予」，报错 `The requested permissions are already under review`。批准后要重新 auth login 一次才落地。
  2. 飞书智能体（如无霸哥）消息 `sender.name` 为空、`sender_type=app`、id 是 `cli_` 前缀；`+chat-messages-list --user-id` 不收 `cli_`，空的单聊搜索不到——让用户先在单聊发一条标记消息再用 `search:message` 定位 chat_id。
- **关键词**: lark-cli, device flow, 授权失效, device_code invalid, proxy EOF, LARK_CLI_NO_PROXY, send_as_user, 管理员审批, 智能体 sender.name 空
