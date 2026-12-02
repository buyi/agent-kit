# JVM 不读 `HTTP_PROXY` 环境变量 → Gradle 直连 dl.google.com「Remote host terminated the handshake」

## Symptom

`npx expo run:android` 构建失败：

```
Could not resolve all files for configuration ':CaptureKit:debugCompileClasspath'.
> Could not download media3-exoplayer-1.2.1.aar
   > Could not GET 'https://dl.google.com/dl/android/maven2/androidx/media3/...'
      > The server may not support the client's requested TLS protocol versions: (TLSv1.2, TLSv1.3).
         > Remote host terminated the handshake
```

误导性极强：报错说「TLS 协议版本不支持」，实际和 TLS 版本毫无关系。

## Context

- macOS，2026-07-20，`/Users/buyi/yongyue/leap_rn_latest`，Gradle 8.14.3
- 本机跑 Clash Verge，代理监听 `127.0.0.1:7897`
- shell 有全套代理环境变量：`HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` = `http://127.0.0.1:7897`

## Root Cause

**JVM / Gradle 不读 shell 的 `HTTP_PROXY` / `HTTPS_PROXY` 环境变量**，只认
`systemProp.*`（gradle.properties）或 `-Dhttps.proxyHost` 启动参数。

所以出现了「curl 通、Gradle 不通」的分裂现象：

```bash
curl https://dl.google.com/.../media3-common-1.2.1.aar   # HTTP 200，1.8s —— curl 读环境变量
# Gradle 绕过代理直连 → 受限网络掐断 → 报成 TLS 握手失败
```

诊断关键：**同一个 URL curl 能通但构建拿不到，就该怀疑「谁读代理配置、谁不读」，
而不是顺着报错去查 TLS 版本 / Gradle 版本 / 镜像源。**

## Fix

写**用户级** `~/.gradle/gradle.properties`（该文件原本不存在）：

```properties
systemProp.http.proxyHost=127.0.0.1
systemProp.http.proxyPort=7897
systemProp.https.proxyHost=127.0.0.1
systemProp.https.proxyPort=7897
systemProp.http.nonProxyHosts=localhost|127.0.0.1|10.0.2.2|*.local
systemProp.https.nonProxyHosts=localhost|127.0.0.1|10.0.2.2|*.local
```

**不要写进仓库的 `android/gradle.properties`** —— 那个文件进 git，写死 `127.0.0.1`
会污染 CI 和其他同事的环境。

`nonProxyHosts` 必须带本地地址：Metro(8081)、adb、模拟器回环 `10.0.2.2` 都要直连。

## Verification

```bash
lsof -nP -iTCP:7897 -sTCP:LISTEN          # 先确认代理真在监听（verge-mihomo）
cd android && ./gradlew :CaptureKit:dependencies --configuration debugCompileClasspath
# 退出码 0；grep "terminated the handshake|Could not GET" 命中数 = 0
# media3-exoplayer / media3-common 正常出现在依赖树里
```

注意别用 `cmd | grep ...; echo $?` 判断成败 —— `$?` 拿到的是管道最后一个命令
（grep/head）的退出码，不是被测命令的。要先重定向到文件再单独取退出码。

## Prevention

- 国内网络 + 本地代理的机器，新克隆的 Android 项目**先建 `~/.gradle/gradle.properties`**，
  别等构建挂了再查。
- 见到「curl 通但某工具不通」，先列出该工具读不读环境变量代理：
  JVM(Gradle/Maven)、Java、部分 Go 程序、Docker daemon 都各有各的代理配置位。
- 相关但不同的坑：真机抓包遗留**全局** `http_proxy` 会伪装成「WiFi 无互联网」，
  见 `cards/2026-07-android-global-http-proxy-leftover-breaks-everything.md`。

## Keywords

gradle, jvm, http_proxy, https_proxy, systemProp, proxyHost, nonProxyHosts,
dl.google.com, TLS handshake, Remote host terminated the handshake, expo run:android,
clash, verge, 代理, 构建失败, media3, maven, ~/.gradle/gradle.properties
