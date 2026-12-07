---
name: android-apk-debug-mitm-repack
description: >-
  Use when preparing a standalone Android APK for local debugging and HTTPS traffic
  inspection (for example with 8083/mitmproxy): runs REA static preflight checks
  (manifest, SSL pinning, OkHttp clients, case-collision detection), repackages the
  APK losslessly inside a Case-Sensitive APFS volume with debuggable=true and
  network_security_config trusting system + user + local mitmproxy CA, aligns with
  16KB zipalign, debug-signs, and verifies installation and run-as on an Android test
  device.
---

# Android APK 调试态 + 网络授信无损重打包与安装

将第三方或发布版 Android APK 在 **不破坏 DEX 与混淆资源** 的前提下，改造为可调试（`debuggable=true`）且信任本机抓包证书（`network_security_config`）的调试包，并完成真机安装验收。配合 `android-8083-panel-observability` 使用。

> **范围与边界**：仅用于本机授权测试设备的调试、QA 排障与被动抓包分析；严禁用于未授权篡改或绕过系统安全确认。

---

## 1. 改包前 REA 静态体检（先看清再动手）

改包前先用 `rea` 确认目标是否存在 SSL Pinning、启动签名校验或资源大小写碰撞（不要盲目改包）：

```bash
APK="/abs/path/to/target.apk"

# 1. 包身份、Manifest、targetSdk、existing networkSecurityConfig、extractNativeLibs
rea inspect-android-package "$APK" --format json > /tmp/rea-pkg.json

# 2. 检查是否真的有 OkHttp CertificatePinner 业务调用（仅 OkHttp 自身 6 个内部类 = 无 Pinning）
rea trace-android-references "$APK" "okhttp3.CertificatePinner" --format json > /tmp/rea-pinner.json

# 3. 检查自定义 TrustManager
rea search-android-classes "$APK" "TrustManager" --format json > /tmp/rea-trust.json
```

**关键判断**：
- 若 `CertificatePinner` 无业务调用且无自定义 `TrustManager` → 只需注入 `network_security_config` 即可全量解密 Java/Kotlin OkHttp、RN `fetch`/`axios` 与系统 WebView 的 HTTPS 流量；
- 若存在业务 Pinning 或反篡改启动校验 → 需结合 `reverse-engineer-anything` 进一步定位相关类并单独评估，不要指望仅改 Manifest 生效；
- **macOS 必查项**：检查 APK 内是否存在仅大小写不同的混淆资源路径（如 `res/-B.xml` vs `res/-b.xml`）。只要存在碰撞，在 macOS 默认大小写不敏感 APFS 上解包会静默覆盖损坏资源，**必须使用下述脚本的 Case-Sensitive APFS 稀疏卷流程**。

---

## 2. 一键无损重打包与静态校验

直接运行配套脚本 [repack_apk_mitm.sh](./scripts/repack_apk_mitm.sh)：

```bash
bash /Users/buyi/yongyue/agent-kit/skills/android-apk-debug-mitm-repack/scripts/repack_apk_mitm.sh \
  --apk /abs/path/to/target.apk \
  --out /abs/path/to/target-rea-mitm-debug.apk
```

可选参数：
- `--ca /path/to/ca.pem`：默认读取 `~/.mitmproxy/mitmproxy-ca-cert.pem`（传 `--no-bundle-ca` 可仅信任 `system` + `user` 而不内嵌 CA 文件）
- `--keystore /path/to/debug.keystore`：默认 `~/.android/debug.keystore`（alias `androiddebugkey`，密码 `android`）
- `--no-cleartext`：不放开 `usesCleartextTraffic`（默认置 `true` 便于本地明文调试）
- `--apktool /path/to/apktool`：默认自动探测 `~/yongyue/jingpin/.tools/bin/apktool` 或 `PATH`

### 脚本自动保证的 6 条硬红线
1. **Case-Sensitive APFS 隔离卷**：自动创建 2GB 稀疏大小写敏感 APFS 镜像并挂载到 `/tmp/apk-repack-cs-*`，`trap` 退出自动卸载删除，彻底杜绝 macOS 大小写资源覆盖（实测可无损处理 611 对碰撞资源的 310MB APK）。
2. **DEX 零改动**：`apktool d -s`（`--no-src`）原样保留全部 `classes*.dex`，避免 smali 回编风险。
3. **双层信任锚点**：向 `res/raw/rea_mitmproxy_ca.pem` 注入本机 `mitmproxy` CA，并写入 `res/xml/rea_network_security_config.xml`，在 `base-config` 与 `debug-overrides` 中同时信任 `system`、`user` 与 `@raw/rea_mitmproxy_ca`。
4. **16KB 页对齐（targetSdk 35/36 必守）**：使用 `zipalign -P 16 -f 4`（**严禁把 `-p` 和 `-P 16` 混用**，`zipalign` 会直接报错退出）。
5. **不破坏 `doNotCompress`**：校验 `resources.arsc`、全部 `.so`、`assets/index.android.bundle`（若存在）均保持 `STORED` 未压缩状态（满足 `extractNativeLibs="false"`）。
6. **四项静态验收全过才落盘**：`zipalign -c -P 16 4`、`apksigner verify --verbose`（v2+v3）、`aapt2 dump badging/xmltree`、`zipfile` 条目完整度检查。

---

## 3. 真机安装与端到端验收

### 3.1 检查旧包与卸载提示
```bash
PKG="<package_name>"
adb shell dumpsys package "$PKG" | grep -E "versionName|versionCode|pkgFlags|flags=|signatures" | head -n 10
```
- 若机上已装同包名发布版（签名不同），`adb install -r` 会因 `INSTALL_FAILED_UPDATE_INCOMPATIBLE` 失败，需先 `adb uninstall "$PKG"`（**会清空该 App 本地登录态与缓存**，提前确认或提醒用户；原包保留在本地随时可回滚）。

### 3.2 安装与 MIUI 弹窗说明
```bash
adb install -g /abs/path/to/target-rea-mitm-debug.apk
```
- 在小米/红米 MIUI 上，`adb install` 可能弹出 10 秒倒计时的「USB 安装提示 / 继续安装」弹窗；超时未点会报 `INSTALL_FAILED_USER_RESTRICTED: Install canceled by user`。
- **原则**：不要尝试破解或绕过系统安全机制；提示用户在手机屏幕或 `http://localhost:8083/panels` 左屏点击「继续安装」（仅当用户远程明确授权在自己可控的测试机上代点当前弹窗时，方可用 `uiautomator dump` 解析按钮坐标后执行点击）。

### 3.3 安装后 4 项真机验收（反假绿）
```bash
PKG="<package_name>"
# 1. 校验 DEBUGGABLE 标志已生效
adb shell dumpsys package "$PKG" | grep -E "pkgFlags|flags="
# 2. 校验 run-as 私有目录可访问
adb shell run-as "$PKG" id
# 3. 冷启并观察耗时与进程存活
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1
# 或明确指定主 Activity：adb shell am start -W -n "$PKG/<MainActivity>"
sleep 5
adb shell pidof "$PKG"
# 4. 截屏核验真实渲染（防白屏/黑屏/闪退假绿）
adb exec-out screencap -p > /tmp/verify-app-launch.png
```
随后按 `android-8083-panel-observability` 核验 `8083` 中的实时日志与 HTTPS 抓包。

---

## 4. 已知限制与排查速查

| 现象 | 原因 | 处理方式 |
| --- | --- | --- |
| 原生 Google Sign-In 返回 `ApiException: 10` (`DEVELOPER_ERROR`) | Google 服务端校验「包名 + 发布版 SHA-1」，Debug 签名不匹配 | 改用 **Email OTP / 密码 / Apple Web OAuth / 游客态** 抓登录后接口；仅在必须测原生 Google 登录且抓包时才需 Root 机写系统证书装原包 |
| 原生 Google Sign-In 返回 `ApiException: 7` (`NETWORK_ERROR`) | GMS 不信任 `mitmproxy` 证书 | 见 `android-8083-panel-observability` 给 `mitm-android :8082` 配置 GMS `ignore_hosts` 直通 |
| 安装报 `INSTALL_FAILED_INVALID_APK` / 找不到 `.so` | `.so` 被压缩或未按 16KB 对齐 | 确认由 `repack_apk_mitm.sh` 生成并通过 `zipalign -c -P 16 4` 与 `STORED` 校验 |
| 某些原生 C++ / RTC / Flutter 流量仍无法解密 | 自带 BoringSSL/OpenSSL 独立建链，不读 Android `NetworkSecurityConfig` | 明确记录边界；Java/Kotlin OkHttp、RN、WebView 流量正常走 `8083` 抓包 |
