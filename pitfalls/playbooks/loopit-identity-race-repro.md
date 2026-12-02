# Playbook：Loopit 身份/埋点竞态复现（统一 tag 探针 + devtools 造状态 + 起火灭火）

## When To Use

排查「冷启动期身份数据未就位导致下游取到空值」这类竞态：埋点 user_id 为空、
接口带错身份、门禁过早放行。也适用于任何需要「造异常状态 → 冷启动 → 抓时序日志」的排查。

实战案例见 `cards/2026-07-loopit-islogined-not-profile-ready-empty-uid.md`。

## Procedure

### 1. 先对齐版本，别套错方案

不同版本埋点架构可能完全不同（1.3.9 无 `GameExposureLifecycle`，1.3.25 有）。
拿到别人写的排查方案，**先逐个核 file:line 在目标 commit 上存不存在**，对不上就重写。

```bash
git log -1 --format='%H %ad %s' <tag>
git branch -r --contains <commit>          # 确认在哪条线上
```

### 2. 埋统一 tag 的探针（三段式）

tag 统一成 `[<问题名>-repro]`，一条 grep 全捞。三个位置对应「因 → 中 → 果」：

| 探针 | 位置 | 打什么 |
|---|---|---|
| **A** 门禁 | 放行判断处（`app/_layout.tsx`） | 判断用到的每个变量 + 最终放行与否 |
| **B** 取值源头 | 构造公共字段处（`TrackContext.buildCommonParams`） | 最终值 + **每个候选源各自的值** + 决定走哪条路的 flag |
| **C** 出口 | 事件入队前（`Track.ts` enqueue 处） | 事件名 + 最终值 + 关联 ID（view_id） |

要点：
- **B 必须分别打出每个候选源**（如 `accountUserId` / `legacyUserId` 分开打），
  否则看不出是哪一层兜底顶上的、谁先到谁后到。
- **打出决定分支的 flag 值**（如 `enable_account`）。flag 常由 AB 后端下发，
  default 只是首次安装的值，**不能靠猜**。
- 高频渲染点的探针加守卫（如 `if (isOtherLoading)`）避免刷屏，
  但要记住这会让你看不到状态翻转的确切时刻。
- 敏感值按需：内部排查、自己设备自己账号可以打全量 ID；对外/共享日志只打「空/非空」。

### 3. 造状态用 devtools 按钮，不用 adb

先判断「要保留的」和「要清掉的」是不是同一个存储实例。同实例（MMKV）→ adb 无能为力，
必须进程内 JS。详见 `cards/2026-07-mmkv-same-instance-keys-no-surgical-adb-clear.md`。

按钮做成独立文件挂进已有 devtools tab（别把宿主文件撑过 400 行拆分线）。
按钮里要**自检并 toast 结果**，别让人猜状态对没对：

```ts
const ok = after.isLogined && !after.accountUserId && !after.legacyUserId;
showTopToast(ok ? "✓ 已就绪，强杀 App 冷启动" : `✗ 状态不对: ...`);
```

配一个「看当前状态」只读按钮，不改状态。

### 4. 抓日志：起火 → 复现 → 灭火

```bash
bash ~/.claude/skills/loopit-focus-storm-triage/capture.sh start android
# 点按钮 → 确认 toast ✓ → 强杀冷启动 → 等复现
adb shell am force-stop com.seedleap.loopitapp
adb shell monkey -p com.seedleap.loopitapp 1
bash ~/.claude/skills/loopit-focus-storm-triage/capture.sh stop
```

### 5. 判读

按 A → B → C 顺序拼时间轴，找「窗口开 → 事件发出 → 窗口关」三个时间点。
**最强证据是同一个关联 ID（view_id）上前后两个事件取值不同** ——
单设备、单次启动、同一次曝光，排除「不同用户 / 统计口径 / 设备差异」所有替代解释。

## Verification

**⚠️ 探针 0 命中时，先证明插桩跑了，再下「没复现」的结论。**

本轮真实教训：第一次抓日志 `[uid-race-repro]` 命中 0，差点判成「复现失败」。
实际是 App 停在 Expo DevLauncher、JS bundle 根本没加载（构建当时挂在 Gradle 代理问题上，
装的还是旧包）。判别方法：

```bash
f=$(readlink /tmp/focus_storm_latest.log)
grep -c "ReactNativeJS" "$f"          # 0 = JS 没跑，探针无从执行
grep -E "ActivityTaskManager.*START.*<pkg>|DevLauncherActivity" "$f"
```

`ReactNativeJS` 为 0 → 不是没复现，是工具没跑起来。

其他自检：
- 正常启动一次，确认探针能打出 flag 值和正常值（对照组）
- 只改 JS 时**不需要重新构建 native**，Metro reload 即可；改了 native 才要 `expo run:android`
- 归档日志到 repo 外：`~/yongyue/loopit-verify-runs/<date>-<platform>-<topic>/`

## Notes

- 探针分支单开（如 `debug/<topic>-repro-<version>`），**绝不合主线**。
  排查完 `git checkout --` 撤回，devtools 按钮一并删。
- 复现成功后别急着停：继续做「修复后 A/B」——用**完全相同**的状态和网络条件再跑一次，
  证明是改动关掉了竞态，而不是碰巧躲过去了。
- 窗口可能比预估宽得多（本例实测 5.4 秒），**先裸跑一轮再决定要不要上 Proxyman**。
  能裸跑复现本身就是重要结论：说明 bug 不挑网络环境。
- 顺手统计窗口内**所有**受影响事件，别只盯最初怀疑的那一个
  （本例发现 11 类事件全中，影响面远超预期）。
