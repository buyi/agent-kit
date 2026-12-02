# Smack ReconnectionManager 网络切换后永久挂死（无 watchdog 即永久断连）

- **日期**: 2026-08-14
- **项目**: leap_loopit_rn / modules/native-im (Android, Smack 4.4.8, XMPPTCPConnection + DirectTLS 5223)
- **关键词**: smack, ReconnectionManager, reconnect wedge, selector lock, airplane mode, network restore, e2e flaky, Connecting banner

## 症状

- 飞行模式恢复后，会话页 `Connecting…` 横幅永不消失；HTTP 同期正常（`chat.conversations` 200）。
- logcat：RM 的 `reconnecting_in` 倒计时在恢复网络后的**一次失败**（`reconnection_failed errorClass=SmackWrappedException` + `connection_closed_on_error: Software caused connection abort`）之后**彻底停发**，连接态永久停在 RECONNECTING。
- 两小时后仍见 `Long monitor contention with owner Smack DefaultReactor Thread #0 … SelectorImpl.lockAndDoSelect … for 809.376s`——Smack 线程卡死在 selector 锁上。
- 表现为 flaky：多数恢复正常（6–18s 内 SM resume），偶发永久挂死。e2e run 实锤：`20260814_050328_A6-aHQ`（FAIL）vs `20260814_075109_wFi0ig`（PASS）。

## 根因

Smack RM 是单线程重试循环，网络切换瞬间的重连尝试可能在 connect/DNS 路径上无限阻塞（selector 锁竞争），循环从此不再调度。若架构上「已建连接的断线重连由 RM 独占」且 transport 层没有网络可用性输入，则**没有任何机器能救**。

## 修复（commit 7430a0b51）

1. `SessionService.onNetworkAvailabilityChanged`：网络 lost→regained 边沿武装救援 job，10s 宽限给 RM 自愈；期满仍未 CONNECTED 且凭证有效 → 用当前 bootstrap 走完整 `transport.connect` 重建连接（自带拆旧连+卸 RM）。锚点日志 `network_regained_rescue_armed` / `network_regained_force_reconnect` / `..._skipped_connected`。
2. `IMClientImpl`：`networkMonitor.isAvailable` → session 的转发 collector。
3. `XmppConnectionSupervisor.shutdown`：未认证/半死连接不走 graceful `disconnect()`（死 socket 上可能阻塞），改 `instantShutdown()`。

## 验证

- `SessionServiceTest` +5 回归（挂死强制重建 / 宽限内自愈让路 / 无 lost 边沿不救 / AUTH_FAILED 不救 / stop 后不救），模块 1156 单测 0 失败。
- 真机 e2e `im.error-offline-recovery` PASS×2 back-to-back；PASS run 日志可见完整锚点链：`rescue_armed` → RM `authenticated resumed=true` → `rescue_skipped_connected`。

## 预防

- 凡「断线重连交给库自带 manager」的设计，必须配一条独立于该 manager 的救援通路（网络恢复边沿 + 宽限期 watchdog + 全新连接对象重建）。
- 对半死连接永远不要 graceful disconnect——它可能阻塞在死 socket 的 write/read 上，把救援路径一起拖死。
- 排查此类问题先看「计时器日志是否停发」：`reconnecting_in` 停发 = 循环死了，不是退避拉长。
