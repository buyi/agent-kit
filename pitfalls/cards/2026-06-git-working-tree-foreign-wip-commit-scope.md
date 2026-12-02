# 工作区混入「别人/并行的未提交 WIP」：commit 只 stage 自己 + 验证「测试为什么变绿」

## Symptom

在一个共享分支（feature/video_share_comment）上改完几个 JS 文件后，发现：

1. 某个共享 source-contract 测试 `playbackAudioSessionArchitecture.test.ts` 我只改了 VideoPreviewModal 段，
   但 `git diff` 里却含**我没写过的 iOS 段改动**（`mode: .videoRecording`→`.default` + 一整块 `shouldReuseCurrentNativeSession`）。
2. 测试「30/30 全绿」，但其中一条 iOS 断言我没碰过却从红变绿——**绿得莫名**。
3. `git status` 在会话里**陆续冒出新的脏 Swift 文件**（CaptureKit `RecordingFacade.swift`、`ReplayKitScreenCaptureService.swift`…），
   越改越多。

## Context

- 多人/多 agent 并行的活跃分支，工作区里**本来就带着别人未提交的 WIP**（录屏 BGM 那条线的 Swift + 测试改动）。
- 我用 `git stash push -- <我的几个文件>` 取证「pre-existing 失败」时，只 stash 了自己的文件，
  没意识到同一个测试文件/相邻 Swift 还有别人的未提交改动。
- 2026-06，Loopit 评论视频音频修复。

## Root Cause

- **工作区不是干净的 HEAD**：别人的未提交改动一直躺在 tracked 文件里。我读「git status」时只扫了一眼、又被
  `| head` / `grep -vE "^\?\?"` 过滤，漏看了那些 Swift 文件，误以为工作区只有自己的改动。
- 那条「莫名变绿」的断言：是**别人的未提交 iOS WIP** 把 `.videoRecording` 改成 `.default` 对齐了源码，
  不是我的功劳。我差点把这归到自己头上、还差点把别人 WIP 一起 commit。
- stash 取证时只看「pre-existing 2 failed」，没意识到 stash 没覆盖别人那部分 → 基线判断本身就含噪。

## Fix

- **commit 永远显式列文件，绝不 `git add -A` / `git commit -a`**：
  `git add path1 path2 ...`，然后 `git diff --cached --name-status` 核对**只有自己的**。
- 删除文件已 `git rm` 过的，**不要再 `git add` 它**——`git add <已删路径>` 会 `fatal: pathspec did not match`
  并让**整条 add 中止**（其余文件没 stage 成功，易误以为都 staged 了）。删除已在 index，单独 add 其余存在文件即可。
- commit 前后都跑 `git status --short | grep -vE "^\?\?"` **看全量 tracked 改动**，确认别人 WIP 仍 unstaged、未被卷入。
- 共享 source-contract 测试（grep 源码那种）若被自己改动牵连，**只 revert/还原自己的 hunk**，别人 WIP 的 hunk 原样留着；
  必要时 `git add -p` 挑 hunk。

## Verification

`git show --stat HEAD` 确认本次 commit 文件全是自己的；`git status` 确认 CaptureKit Swift / Podfile.lock /
arch 契约仍 ` M`（unstaged、未提交）。本会话两个 commit（5ea6326ac / 418dbe852）都这样核过。

## Prevention

- 进活跃分支先 `git status` 全量扫一遍，**记下哪些脏文件不是自己的**；别用 `| head` 把列表截断。
- 「测试突然全绿」要追问**为什么绿**——可能是工作区里别人的改动，不是你的。绿得意外 = 先怀疑环境不干净。
- 用 `git stash` 取「pre-existing」基线时，注意 stash 只动你指定的文件，别人未提交改动仍在 → 基线含噪，
  真要纯净基线得 `git stash -k`/全量 stash 或临时 worktree。
- 报「我改了什么」时如实区分**自己的 hunk vs 工作区既有 WIP**，不贪功也不背锅。

## Keywords

git, working tree, 未提交 WIP, 并行分支, git add 显式文件, git add -A 禁用, git rm pathspec fatal, git stash 取证, pre-existing 失败, source-contract 测试 莫名变绿, commit 范围, git add -p, CaptureKit, 别人的改动
