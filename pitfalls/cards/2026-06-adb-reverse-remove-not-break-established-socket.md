# adb reverse --remove 不断已建立的 socket：要造真断连得停服务端

## Symptom

想在真机上造"网络断开"来测重连/发送失败：app 经 `adb reverse tcp:5222 tcp:5222`（USB 隧道）连本机 docker MongooseIM。执行 `adb reverse --remove tcp:5222` 后立刻发消息——**消息照样秒发成功**（`send_message_accepted` / `state=SENT`），断连日志为空，根本没断。

## Context

- 真机 XMPP/长连接走 `127.0.0.1:5222` → adb reverse（USB）→ 宿主 docker。
- 目标：造断连覆盖 transport reconnect 退避 + outbox 待发/重试分支。

## Root Cause

`adb reverse --remove` 只移除"监听/新建连接"的反向映射，**不杀已经建立的那条 forwarded socket**——既有 TCP 连接继续通，发送照常成功。`svc wifi/data disable` 也没用：USB 隧道走 adbd loopback，不经 wifi/蜂窝。

## Fix

要造真断连，从**服务端**掐（脚本在宿主机上可直接 docker 操作）：

```bash
docker stop <mongoose容器>     # 连接立刻断 → state_changed CONNECTED→RECONNECTING + reconnect_attempt_failed(退避)
# … 此时发消息进 outbox 待发 …
docker start <mongoose容器>    # 重连 → drain → send_success
```

务必带 trap 兜底，保证异常退出也 `docker start` 起回来：
```bash
trap "docker start ${CTR} >/dev/null 2>&1" EXIT
```
注意：trap **不响应 SIGKILL**；停的是共享服务端，要确认自己独占、且默认关闭（opt-in flag）。

## Verification

`docker stop` 后 logcat 出现 `to=RECONNECTING` / `reconnect_attempt_failed`；`docker start` 后出现 `to=CONNECTED` / `send_success`；跑完容器 `Up`。

## Prevention

USB-隧道 长连接造断连，别指望 `adb reverse --remove` 或关 wifi/data——只有停服务端有效。这类破坏共享服务的操作做成 opt-in flag + trap 恢复，并先确认独占。

## Keywords

adb reverse --remove, USB 隧道, established socket, XMPP, MongooseIM, docker stop, 断连, reconnect, RECONNECTING, SmackSaslException, outbox, svc wifi disable 无效, trap EXIT, SIGKILL
