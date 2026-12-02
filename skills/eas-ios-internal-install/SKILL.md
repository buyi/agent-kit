---
name: "eas-ios-internal-install"
description: "Use when an EAS internal-distribution iOS build will not install on an iPhone or iPad — errors like 「无法验证其完整性」/「无法安装\"App\"」/ \"cannot be installed because its integrity could not be verified\" / 「未受信任的开发者」, or when registering a new test device (UDID), running eas device:create, adding devices in the Apple Developer portal, regenerating an ad-hoc provisioning profile, or asking which eas build profile to use for internal testing on Loopit."
---

# EAS iOS 内测包装不上机 · 排障与设备登记

## 核心原理（先记住这一条）

**ad-hoc 描述文件里的设备 UDID 列表，是「打包那一刻」从 Apple 拉的快照，签进 IPA 后就冻结了。**

装 App 时 iOS 拿本机 UDID 比对这份名单，不在名单里就拒装。

由此推出两条铁律：

1. **登记设备不追溯。** 已打好的包不会因为你事后加了设备而变得能装。**必须重打。**
2. **登记了 ≠ 进了新包。** 打包时若复用了旧 profile，新设备照样不在里面。**必须强制重新生成 profile。**

第 2 条是这个问题最常见的复发原因：加了设备、也重打了包，还是装不上，因为 profile 根本没变。

## 症状 → 根因速查

| 手机上的报错 | 根因 | 处理 |
|---|---|---|
| 「无法安装"X"，因为无法验证其完整性」<br>"integrity could not be verified" | 本机 UDID 不在包的 profile 名单里（占九成）；也可能是证书过期/被吊销 | 走下面「标准流程」 |
| 所有人都装不上，不只一台 | Apple 开发者账号年费过期，或 distribution 证书被 revoke | 查账号状态，重签 |
| 装上了，启动报「未受信任的开发者」/「无法验证开发者」 | 需区分信任、在线验证与签名有效性 | 核对签名/profile 后，按下面「已安装但无法启动」检查 |
| 装上了，启动闪退/报需要开发者模式 | iOS 16+ 未开开发者模式 | 设置 → 隐私与安全性 → 开发者模式 → 开 → 重启 |
| 点安装后卡住 / 「此App暂时不可用」 | 下载链接失效或网络问题，与签名无关 | 重新取 build 链接 |

## 标准流程（新设备上机）

### 已安装但无法启动：不要一律重打包

先核对实际 launch 错误、设备解锁/开发者模式、签名/profile 有效期与 UDID；同证书旧包
可运行并不能证明新包已通过本次在线验证。需要系统信任时由用户在「设置 → 通用 →
VPN 与设备管理」完成；用户已确认后重新 launch，并以产品页面核验。

若提示「需要互联网连接以验证是否信任开发者」且签名条件正确，排查设备实际网络。
Loopit 联调已实测恢复的路径如下；用户可能口称「flash/FlClash VPN」，但本轮设备
实际安装的是 **Clash Mi**。先查设备上真实应用名和系统 VPN 配置，不按口称猜 bundle ID。

1. 记录原隧道，断开 WireGuard（本轮为 Wg-new）。
2. 连接设备已有的 Clash 类可达网络。**应用开关点击成功不代表连接成功**：本轮
   Clash Mi 内点击后仍显示「未连接」，最终从「设置 → VPN」选中 Clash Mi，再打开
   「VPN状态」开关，等待系统明确显示「已连接」。不改订阅、节点或证书。
3. 保持该网络，再启动新安装的 App。**首次重试仍可能报同样的验证错误**；本轮保持
   Clash Mi 连接、检查系统状态后，约五分钟后再次启动成功并进入首页，期间没有重签、
   重装或手动信任。这个间隔是观察记录，不是固定等待时长，也不能证明具体验证请求的耗时。
   首次失败时先关闭旧提示、核对连接和新的系统错误，再决定是否重试，不反复切 VPN。
4. 「设置 → 通用 → VPN与设备管理」可能没有开发者信任条目，本轮即如此；不要让用户
   寻找不存在的按钮。只有确实出现系统信任/认证步骤时交给用户完成。
5. 以系统 launch 成功、目标 App 确实前台运行及产品页面截图确认启动恢复。可关注
   `ppq.apple.com` 作为在线验证诊断线索；未捕获该请求时，不声称已经证明它的成功或根因。
6. 启动验证通过后断开 Clash，恢复原 WireGuard；在 App 内触发新业务请求，以正确抓包
   面板的新时间戳、实际 API host 和响应确认业务链路恢复。VPN 图标不能替代这个检查。

这是该联调设备的网络处理路径，不是所有启动失败的通用解法，也不替代证书过期、
吊销、profile 与 UDID 检查。保持可达网络后仍失败时，保留新的 launch 错误与系统诊断，
不要无界重试或盲目重签、重装。启动恢复与 WireGuard 抓包恢复分别验收、分别报告。

### WireGuard 抓包导致在线验证失败的已证实线索

2026-10-22 mitm-ios 日志多次记录 `ppq.apple.com` 的 `Client TLS handshake failed`，
新验证副本安装后再次复现。仅对 `^ppq\.apple\.com:443$` 设置 mitmproxy `ignore_hosts`，
保留原始 TLS、不解密该验证域名；本轮随后在保持 WireGuard 的情况下新副本 launch 成功，
再用目标前台与首页截图复核。业务 API 仍需单独确认 HTTP 响应。不要以关闭证书校验、
替换系统信任或将全部业务域名排除抓包来处理。规则已加到 Loopit panels 的 iOS 启动参数。

另一个独立问题是服务监听但长期无新 wire；本轮原服务曾报 `No route to host`，重启原参数
iOS 抓包服务后即恢复正式 API HTTP 200。不能把端口正常当成隧道健康，不能将后续 DNS
调整误报为恢复原因。198.18.* 可能是 Clash 的正常 fake-IP，不凭地址本身判定 DNS 故障。
参考：[mitmproxy 官方忽略域名说明](https://docs.mitmproxy.org/stable/howto-ignoredomains/)。

界面控制、syslog 和抓包通道分别验收，详见
[设备控制与日志取证合同](../loopit-device-harness/references/runtime-integration.md)。

### 1. 登记设备 UDID —— 两条等价路径

| | `eas device:create` | Apple Developer 后台 |
|---|---|---|
| 操作 | CLI 出二维码/链接 → **手机 Safari** 打开 → 装描述文件 → 自动回传 | [Devices 页](https://developer.apple.com/account/resources/devices/list) → ⊕ → 手填 UDID；Edit 可批量 |
| UDID 来源 | 设备自己上报，**不会错** | 手输，**填错不报错、静默失效、白占名额** |
| 适合 | 远程给别人装、对方不会查 UDID | 你已有 UDID、批量加人 |

> 两条路等价，都是往同一个 Apple Devices 列表里写。别只记住 CLI 那条。

Chrome 打不开 `device:create` 链接，必须 Safari。

### 2. 等设备变可用

Apple 提示 "may become available in 24 to 72 hours"，实测通常几分钟到十几分钟。
**判据是 Devices 列表里 Status 列变可用，不是干等时间。**

### 3. 强制重新生成 provisioning profile ← 别跳过

```bash
eas credentials
# → iOS → 选 build profile（如 preview）→ Provisioning Profile → Remove
```

或在 `eas build` 交互中遇到 "reuse existing provisioning profile?" 时选 **No**。

非交互/CI 跑的 build 不会问，一定会复用旧的 —— 所以 CI 场景必须先手动 Remove。

### 4. 打包 + 安装

```bash
eas build --platform ios --profile preview
eas build:list      # 拿安装链接
```

手机 Safari 打开链接 → Install。

## Loopit 项目：选哪个 build profile

（`leap_loopit_rn/eas.json`，bundle id `com.seedleap.loopitapp`）

| profile | 用途 | 环境 |
|---|---|---|
| `preview` | **日常内测首选**，测试环境 | `APP_ENV=test`，scheme `leaprn-test`，`ReleaseTest` |
| `production-internal` | 正式环境配置但走内测分发，不上架 | `APP_ENV=prod` |
| `development` | 需连 Metro 的 dev client | `developmentClient: true` |
| `production` | 上架，`distribution: store`，**装不到未登记设备上** | |
| `*-universal` | 同名 profile 的全架构版（默认只出 arm64-v8a，仅影响 Android） | |

Apple Team：`FTAMXTYKF7`（Beijing SeedLeap Intelligent Technology Co., Ltd.）

## 设备台账管理

**列表里唯一的人类线索是 `Name`，它来自手机自己的「设置 → 通用 → 关于本机 → 名称」。** UDID 不含身份信息，前缀（如 `00008140`）只是 SoC 代次，**前缀相同不代表同一台机器**。

所以登记完立刻改名，写成 `姓名-机型-用途`：

```bash
eas device:rename      # 只改 EAS 侧展示名，不影响签名，随时可改
```

查一台手机的 UDID：

```bash
xcrun xctrace list devices
```
或 Finder 侧栏点设备 → 点一下序列号那行会循环切换出 UDID；或 Xcode → Window → Devices and Simulators。

**100 台名额的真正风险不是用满，是离职/换机后没人清理。** Apple 每账号每类设备上限 100，**一年只能重置一次，重置那一刻所有已发出的内测包全部失效**。从第一台起就把名字写清楚，比事后考古便宜得多。

`eas device:list` / `eas device:delete` 管理；命令会问 Apple team，选 `FTAMXTYKF7`。

## 常见错误

- **只重打包、没清 profile** —— 最常见。见铁律 2。
- **先打包后登记设备** —— 顺序反了，登记不追溯，得再打一次。
- **以为 `device:create` 是唯一入口** —— 网页后台批量加更快。
- **用 Chrome 打开注册链接** —— 必须 Safari。
- **网页手填 UDID 填错一位** —— Apple 只校格式不校存在性，事后看一切正常，实则永远装不上。
- **拿 `production` profile 的包给未登记设备装** —— 那是 store 分发，只能走 App Store/TestFlight。
- **靠 UDID 前缀认人** —— 前缀是芯片代次，不是身份。
