# 抓 native-feed 日志：必须带全 4 个 tag（只过滤 newnativefeed 会丢音频/池化整条线索）

## When To Use

排查 `modules/native-feed` 相关的任何问题：音频不出声/闪断、WebView 白屏、
slot 驱逐、前后台生命周期、广告链路、活锁。

> ⚠️ 一条都抓不到时，先排两个前置门（都不是 tag 问题）：
> 1. [logcat 被 gralloc4/GPUAUX 刷屏](../cards/2026-08-logcat-noise-tags-drown-app-logs.md) —— 抓取一律带 `--pid`
> 2. [`FeedLog` 的 FLAG_DEBUGGABLE 门控](../cards/2026-08-feedlog-debuggable-gate-test-package.md) —— `.test` 包只出 `e` 级

## Procedure

**tag 清单**（`core/NativeFeedConstants.kt`，`PREFIX = "newnativefeed"`）：

| tag | 谁在用 | 关键日志 |
|---|---|---|
| `newnativefeed` | Presenter / SlotManager / Cell / 广告 | `[paging]` `[feed]` `[cell]` `[ads]` `[trace]` |
| `newnativefeed-Audio` | `AudioController` | `[thaw]` `[audio]` `[playback-mute]` `[drag-audio]` `[switch-audio]` |
| `newnativefeed-Pool` | `WebViewPool` | `[pool]` acquire/reclaim/resumeActiveAudio |
| `newnativefeed-PoolModule` | `WebViewPoolModule` | `[lifecycle]` onHostPause/Resume |

**正确抓法**：

```bash
adb logcat -c
adb logcat -s newnativefeed newnativefeed-Audio newnativefeed-Pool newnativefeed-PoolModule \
  > /tmp/nf.log
```

**必须持续落盘，不要靠 `logcat -d` 事后捞**——buffer 轮转很快（实测几分钟就丢），
且不同 tag 的可见范围不一致。

macOS 注意：**没有 `timeout` 命令**（那是 GNU coreutils），
用后台任务 + 事后 kill，或装 `gtimeout`。

## Verification

抓完先做阳性对照，确认 tag 齐全：

```bash
for t in newnativefeed newnativefeed-Audio newnativefeed-Pool newnativefeed-PoolModule; do
  printf "%-28s %s\n" "$t" "$(grep -c "$t:" /tmp/nf.log)"
done
# 任一为 0 → 该模块没输出或 tag 写错，先解决再分析
```

RN 侧 JS 日志（`createLogger` 出来的）**基本不进 logcat**——
实测整个 buffer 只有个位数 `ReactNativeJS`。需要 RN 侧状态时，
要么改走 native 通道输出，要么在 native 侧补等价埋点，别指望 grep 到。

## Notes

- 2026-07-27 排查 `AUDIO MISMATCH` 时，因为全程只过滤了 `newnativefeed`，
  `AudioController` 的 `[thaw] DEFERRED by overlayPaused` 一直看不见，
  导致先推出一个错误的"两个 lifecycle listener 顺序竞态"结论。
  补上 `-Audio` 后当场闭环。
- 同一现象常常横跨多个 tag 且在**同一毫秒**发生，分析时按时间戳合并看：
  `grep -E "..." /tmp/nf.log | sed 's/[0-9]* *[0-9]* [DWIE] //'`
- 相关卡片：`cards/2026-07-diagnostic-assertion-missing-defer-condition.md`
