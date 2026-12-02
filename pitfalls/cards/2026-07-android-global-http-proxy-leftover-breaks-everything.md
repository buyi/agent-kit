# Android 真机抓包遗留全局 HTTP 代理,伪装成"WiFi 连不上"

## Symptom

- 小米真机(M2104K10AC)WiFi 详情显示「已连接到设备,但无法提供互联网连接」
- expo dev client 加载 bundle 报 `java.net.ConnectException: Failed to connect to /192.168.20.105:8080`(与当前输入的任何 dev server 地址无关,force-stop + deeplink 显式传 localhost 也一样)
- Loopit app 扫码功能 toast:`Scanning failed: Waiting for the Barcode UI module to be downloaded`
- logcat:`PlayCommon: Failed to connect to play.googleapis.com ... after 40000ms`
- 迷惑点:`adb shell curl` 测 localhost/外网/Mac 全部通(curl 是 native 二进制,不吃 Java 代理配置),网络层逐层排查全绿

## Context

2026-07-06,Redmi K40 游戏增强版(chopin,Android 13/MIUI),Loopit RN debug 包 + expo dev client。此前 2026-07-02 在这台设备做过 IM link_card 契约真机抓包。

## Root Cause

抓包时设置的**设备级全局 HTTP 代理**没清:

```
settings get global http_proxy  →  192.168.20.105:8080
```

Mac DHCP 换了 IP(.105→.129)后代理成死地址。所有走 Java 网络栈(okhttp)的流量——bundle 下载、Google 联网检测(captive portal check)、GMS 模块下载、业务 API——全部撞死在 192.168.20.105:8080。联网检测失败 → 系统把 WiFi 标成"无互联网" → 用户以为是 WiFi 问题。

## Fix

```bash
adb shell "settings put global http_proxy :0"
adb shell "settings delete global global_http_proxy_host"
adb shell "settings delete global global_http_proxy_port"
adb shell "settings delete global global_http_proxy_exclusion_list"
```

配套(本次一并做的加固):
- `adb reverse tcp:8081 tcp:8081` + dev client 用 `http://localhost:8081`——Mac 换任何网段都免疫(拔线/重启 adb 后需重新执行)
- 国行设备联网检测走 Google 会被墙,可换国内检测地址消除"无互联网"误标:
  `settings put global captive_portal_https_url https://connect.rom.miui.com/generate_204`(http/fallback 同理)
- deeplink 直达加载:`am start -a android.intent.action.VIEW -d 'leaprn://expo-development-client/?url=http%3A%2F%2Flocalhost%3A8081'`(scheme 见 app.json `"scheme"`)

## Verification

- 清代理后 deeplink localhost:8081 → bundle 进度条出现 → app 完整加载到登录页,验证码发送成功(后端 API 通)
- `settings get global http_proxy` → `:0`

## Prevention

0. **先问要不要抓包**:自家 app 调自家 API,优先零代理手段——app 侧解码入口加临时 log(logcat 直读)/ `run-as` 反查落库结果 / 找后端要样本。MITM 抓包留给"看不受控流量"(三方 SDK、无源码 app)的场景。
1. **抓包结束必须立刻清全局代理**;抓包 SOP 里"设代理"和"清代理"成对出现。真要设代理,按侵入性选:单 SSID 手动代理(UI 可见)> `adb reverse + 127.0.0.1:port`(拔线自动失效)> 全局 http_proxy(全网络生效+UI 不可见+重启不消失,**尽量别用**)。
2. 排查"设备网络不通"先一条命令看代理:`adb shell settings get global http_proxy`——它伪装成 WiFi 故障、Google 服务故障、dev server 故障,而且 `adb shell curl` 测不出来(native 不吃 Java 代理)。
3. dev server 连接一律 USB reverse + localhost,不依赖 LAN IP(会随 DHCP/SSID 漂移;本机就有 Seedleap 192.168.6.x 与 seedleap-guest 192.168.20.x 两个网自动切换)。
4. app 报错里的陌生 `IP:port`,先问"谁会持久化地址":运行时存储(prefs/DataStore/MMKV)、APK 烘焙(`react_native_dev_server_ip`)、**系统全局代理**——本次前两处都查了才想到第三处,下次倒序查。

## Keywords

adb, http_proxy, settings global, 抓包, Charles, whistle, captive portal, 无法提供互联网连接, expo dev client, ConnectException, adb reverse, localhost, MIUI, 小米, Barcode UI module, play.googleapis.com timeout
