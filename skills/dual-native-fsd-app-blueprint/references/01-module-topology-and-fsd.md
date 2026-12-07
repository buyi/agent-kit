# 01 · 3+1 物理 FSD 拓扑与 5+3 领域切分铁律

## 1. 严格单向依赖 DAG

```text
+1 App Shell (Android :app ⇄ iOS <App>.xcodeproj)
        │  唯一允许持有具体硬件 Runtime 与全量组装（0 业务规则）
        ▼
Layer 3 · Page (N 个独立页面模块，严禁同层 Page* 互引！)
        │
        ▼
Layer 2 · Biz (5 核心业务领域 + 3 跨页协调器；纯 Kotlin / Pure Foundation，0 UI 依赖)
        │
        ▼
Layer 1 · Infra (8 个 100% 业务无关基础底座)
```

### 物理隔离强制规则
- **Android**：每个模块必须是独立 Gradle subproject（`settings.gradle.kts`），依赖靠 `build.gradle.kts` + 静态门禁校验，禁 `api(...)` 透传泄漏下层。
- **iOS**：单 Local Swift Package（`Packages/<App>Kit/Package.swift`）内建 24 个 `.target` 与 `.library`；Xcode 主工程仅负责 `App/` 组装壳层，通过 `XCLocalSwiftPackageReference` 挂载。
- **禁垃圾桶目录**：全仓任何位置禁止出现 `utils/`、`helpers/`、`common/`、`lib/`，功能必须归位到明确职责的 `Infra*` 或 `Biz*`。

---

## 2. 业务层 `5 + 3` 标准切分法

### 切分第一性原理
> **按「数据所有权 + 事务一致边界 + 变更原因」切，绝不按 UI Tab 切！**  
> 反例：若建 `BizHome` / `BizScreen` / `BizProfile`，则「首页点卡片 → 进聊天 → 更新会话列表未读数」必然演变成循环依赖。

### A. 5 个核心业务域（可按产品微调，总计保持 4~6 个）

| 业务域 | 唯一事实源 | 独立成块的根本原因 |
| --- | --- | --- |
| `BizAuth` | 登录态、Token 生命周期、`40110` 原子退登、年龄/合规分级、推送授权漏斗 | 唯一有权触发“全端清空回登录页”的根安全边界 |
| `BizUser` | 真人资料、头像框、1:N 剧内人设卡、关注关系、收藏记忆、多语种偏好 | 跨会话沉淀的用户资产，生命周期长于单次消费 |
| `BizFeed` | 内容目录、推荐/发现/搜索/筛选、点赞/评论、UGC 创作草稿、通知 | 内容的供给与分发一体两面，高读缓存、可无缝热切 `MOCK/LIVE` |
| `BizChat` *(核心消费引擎)* | 会话状态、树状消息/分支、单活流式生成、推理档位/记忆、留存养成状态 | 最重高频主战场；核心消费与情感/养成反馈需在同一事件闭环 |
| `BizBilling` | 订阅权益、分桶余额（过期优先扣减）、签到、防丢单收据恢复账本 | **财务强一致红线**：账号退登绝不能清空未核销计费账本 |

### B. 3 个跨页控制面协调器（防止 `Page*` 互引）

| 协调器 | 职责 |
| --- | --- |
| `BizRouter` | 强类型 `AppRoute` + URI 解析 + 4 闸门（白名单/归一化/350ms 去重/鉴权与冷启缓冲）+ `RouteRendererRegistry`（`NATIVE / WEB / DYNAMIC_SURFACE`） |
| `BizAudioArbiter` | 跨页面多声道仲裁（视频 / TTS / 录音 / 通话）+ Key 幂等 `PauseTicketMap(ownerId)` + 拔耳机即停 |
| `BizHostBridge` | WebView / 动态插槽调原生的 **8 原子白名单协议**（`getContext/getAuthHeader/navigate/close/track/openPaywall/share/pickMedia`）+ HTTPS 严格域名校验 |

### C. 演进拆分触发点（防早期过度拆包）
仅当出现以下明确拐点时再新增 `Biz*` 模块：
1. 强地区年龄/内容合规 SDK → 从 `BizAuth` 拆 **`BizCompliance`**；
2. 上 RTC 实时音视频通话 → 新增 **`BizCall`**；
3. 创作者商业化提现或重度养成膨胀 → 从 `BizFeed` 拆 **`BizCreator`** / 从 `BizChat` 拆 **`BizBond`**。

---

## 3. Infra 8 模块标准基座

| 模块 | 标准职责 |
| --- | --- |
| `InfraBase` | 身份常量、`InfraKeysConfig` 占位隔离、`RuntimeConfigStore(MOCK/LIVE)`、`AppErrorCode`、`AppClock` |
| `InfraStorage` | 5 分区枚举 + `PartitionedKeyValueStore` + CRC32 校验原子文件存储（`.nlkv` + `putAndVerify`） |
| `InfraNetwork` | HTTP 客户端 + 真实 SSE 流式消费 + 容错信封解析 + `/api/v2/*` 路径适配 + `SseWatchdogTracker` |
| `InfraAb` | Compass 4 级优先级（`LOCAL_OVERRIDE > EXPERIMENT > REMOTE_CONFIG > DEFAULT`）+ 6 刷新源 + `AB_CACHE` |
| `InfraAnalytics` | 契约事件常量 + 公共属性 + 有界 Outbox（cap 512）+ 批量上报器 |
| `InfraObservability` | `AppLogger` + `ColdStartTracker` + `CrashGuardEngine`（200 环面包屑 / LoopGuard / SafeMode 3 次降级 / Tombstone） |
| `InfraMedia` | 3 槽视频池纯状态机 + 平台播放器 Runtime + 单栈图加载 + TTS + 16kHz PCM 录音 + 缩放看图/特效 |
| `InfraUI` | 自动生成的 `GeneratedTokens` + 设计系统组件 + 多语种 `AppStringsCatalog`（含 RTL） |
