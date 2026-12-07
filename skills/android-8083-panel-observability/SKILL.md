---
name: android-8083-panel-observability
description: >-
  Use when setting up, troubleshooting, or capturing live Android app logs and
  decrypted HTTPS network traffic on the local 8083 three-pane workbench
  (~/yongyue/loopit-panels: device-mirror :8787 + mitmweb :8082 WireGuard :51821
  + /wire/* + /evidence/*). Supports any Android package (not only Loopit),
  verifies device-mirror liveness and package-dropdown visibility, configures
  mitmweb 12.x ignore_hosts passthrough for GMS/pinned system domains without
  restarting mitmweb, and queries denoised logcat and HTTP wire events.
---

# Android 8083 三屏工作台日志与网络观测

将本机 `~/yongyue/loopit-panels`（`http://localhost:8083/panels`）拉起到健康可用状态，使任意已授信 Android App（如 Loopit、Tipsy 等）都能在 `8083` 稳定产出**实时日志**与**全量解密 HTTPS 网络请求**。若目标 APK 尚未信任 `mitmproxy` CA，先配合 `android-apk-debug-mitm-repack` 处理 APK。

---

## 1. 端口与组件拓扑

| 组件 | 端口 / 路径 | 职责与注意点 |
| --- | --- | --- |
| `panels-android` | `http://localhost:8083/panels` | Android 三屏总入口（反代 `mitmweb` 并摘除 `X-Frame-Options` / `CSP`） |
| `device-mirror` | `http://localhost:8787` | 左屏：scrcpy 投屏 + 时钟归一 logcat（`/api/status`、`/api/logs?package=<pkg\|all>&from=`、WS `/ws`） |
| `mitm-android` | `127.0.0.1:8082` + UDP `51821` | 右屏：WireGuard 模式 `mitmweb`，带 `wire_tap.py` 脱敏落盘 `wire/android-*.ndjson` |
| `/wire/*` | `http://localhost:8083/wire/*` | 脱敏实时流 API（`status` / `mark` / `query` / `wait`），**默认仅录 `path` 匹配 `r"/api/"` 的 HTTP** |
| `/evidence/*` | `http://localhost:8083/evidence/*` | 抓包+日志+截图同轴取证（默认按 `APP_PACKAGE=com.seedleap.loopitapp` 筛日志；第三方包查日志直走 `:8787/api/logs`） |

---

## 2. 一键脚本速查（[panel8083.sh](./scripts/panel8083.sh)）

脚本位置：`/Users/buyi/yongyue/agent-kit/skills/android-8083-panel-observability/scripts/panel8083.sh`

```bash
P8083="/Users/buyi/yongyue/agent-kit/skills/android-8083-panel-observability/scripts/panel8083.sh"

# 1. 全链路体检（端口 + 8787 logs 真活度递增 + 红米 tun0 / http_proxy + 目标包是否在下拉框可见）
bash "$P8083" check --package ai.lightspeed.tipsy

# 2. 幂等拉起缺失组件（如 device-mirror :8787 DOWN）
bash "$P8083" up

# 3. 新装 APK 后若 8787 下拉框看不到新包，仅安全重启 device-mirror 刷新已安装包缓存
bash "$P8083" up --restart-dm

# 4. 动态配置 mitm-android :8082 的 GMS / Google 鉴权域名直通（不重启 mitmweb，不丢已有抓包）
bash "$P8083" set-gms-passthrough

# 5. 操作前打时间基线 mark
bash "$P8083" mark tipsy-verify

# 6. 按包名拉去噪后的实时业务日志（并统计 SSL/Crash 行数）
bash "$P8083" logs ai.lightspeed.tipsy -60s

# 7. 查询 mark 之后的脱敏 HTTP 接口抓包（/wire/query）
bash "$P8083" wire 60s tipsy

# 8. 查看 mitm-android.out 近期 TLS 握手失败（区分业务未授信 vs 系统/GMS 域名）
bash "$P8083" tls-errors
```

---

## 3. 标准排查与接线流程

### Step 1：拉起服务并核查「真活度」
1. 执行 `bash "$P8083" check --package <pkg>`：
   - 若 `device-mirror :8787` 或 `panels-android :8083` / `mitm-android :8082` 为 `DOWN`，运行 `bash "$P8083" up`；
   - **真活度红线**：不要只看 `http=200`，必须确认连续两次请求 `http://localhost:8787/api/status` 时 `logs` 数值递增；若停滞，运行 `bash "$P8083" up --restart-dm` 恢复；
   - 检查红米网络状态：
     - `adb shell ip route show table all | grep tun0` 必须见到 `10.0.0.1 dev tun0`（否则先在手机 WireGuard 打开 Android 抓包隧道，二维码见 `~/yongyue/loopit-panels/wg-qr.sh`）；
     - `adb shell settings get global http_proxy` 应为 `null` 或 `:0`（若有历史 Wi-Fi 代理残留，先清掉避免假断网）。

### Step 2：让目标 App 在 `8083` 左屏正确出日志
- **已安装包缓存坑**：`device-mirror/src/server/processes.js` 只在启动时跑一次 `pm list packages` 缓存 `installed`。**若目标 App 是在 `device-mirror` 启动之后才首次安装的，即使进程已启动也不会出现在下拉框 `meta.apps` 里**。
  - 验证：`bash "$P8083" check --package <pkg>` 看 `in_meta_apps=true`；若为 `false`，先确保 App 已安装且在跑，再跑 `bash "$P8083" up --restart-dm`。
- **浏览器切换**：打开 `http://localhost:8083/panels`，在左屏左上角下拉框将默认的 `com.seedleap.loopitapp` 切为目标包名（会保存在浏览器 `localStorage["mirror.package"]`）。
- **Agent / 终端拉日志**：使用 `bash "$P8083" logs <pkg> <from_ms_or_-60s>`，自动剔除红米联发科高噪 Tag（`FileUtils`、`gralloc4`、`TrafficStats`、`OpenGLRenderer`、`libMEOW`、`SQLiteLog`、`[okhttp]:`、`CtaAdapter`）。

### Step 3：验证 `8083` 右屏 HTTPS 解密抓包与分诊
1. **打基线 + 触发请求 + 核对**：
   - 操作前执行 `bash "$P8083" mark <label>` 拿到 `MARK_TS`；
   - 启动或操作目标 App；
   - 执行 `bash "$P8083" wire "$MARK_TS"`（查 `/wire/query` 中 `/api/` 业务接口）与 `bash "$P8083" tls-errors`（查 `mitm-android.out`）。
2. **三类常见抓包故障分诊**：
   - **目标业务域名报 `Client TLS handshake failed ... ssl/tls alert certificate unknown`**：说明目标 APK 未信任用户/`mitmproxy` CA（或有 Pinning），转 `android-apk-debug-mitm-repack` 重打包授信；
   - **GMS / Google 域名（`android.googleapis.com`、`clientauthconfig.googleapis.com`、`play.googleapis.com`、`accounts.google.com`）报 `certificate unknown`**（例如登录报 `7: NETWORK_ERROR`）：运行 `bash "$P8083" set-gms-passthrough`，通过 `mitmweb 12.x` API（`mitmproxy-auth-8082` Cookie + Tornado `_mitmproxy_xsrf` 双提交）热更新 `ignore_hosts` 直通，**不重启 `mitmweb` 也不丢流**；
   - **`mitmweb` 右屏能看到请求但 `/wire/query` 查不到**：`wire_tap.py` 默认 `wire_http_filter = r"/api/"`，仅落盘路径含 `/api/` 的接口；CDN、配置 JSON 或非 `/api/` 路径直接看 `8083` 右屏 `mitmweb` 或用 `bash "$P8083" mitm-flows <since_ms> [host_substr]` 查看摘要（不打印敏感 Header/Token）。

---

## 4. 安全与隐私红线
- 严禁读取、打印或写入 `~/yongyue/loopit-panels/wg/` 私钥、`~/.mitmproxy/mitmproxy-ca.pem` 或 `mitmweb /state` 返回的 WireGuard `PrivateKey`。
- 排查抓包优先使用已脱敏的 `/wire/*` 接口；读取 `mitmweb /flows.json` 时只输出 `method`、`host`、去 query 的 `path`、`status`、`error`，禁止把 `Authorization`、`Cookie`、`JWT`、`access_token` 原样输出到对话或文件。
- 不随意全局 `killall node` 或停掉整个 `loopit-panels`（还有 iOS `8085` 与 Profile `8096` 共用）。
