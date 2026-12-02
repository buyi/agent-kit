# 旧分支 + 没 fetch 的 remote-tracking ref → 「这功能从来没做过」证据充分但整体为假（白做一遍）

## Symptom

调查「Android 分享作品到私信，发送失败后聊天页没有 retry 按钮」，取证做得很足：

- 翻遍 `GameCardMessageViewHolder.kt` 的**每个历史版本**，`grep OutgoingSendIndicator` 命中数全是 0；
- `OutboxServiceTest.kt` 里 7 条 retry 用例，`grep game_card` 零命中；
- iOS `IMLocalGameCardMessageCell.swift` 同样零命中。

据此下结论：**「双端都没做过，这是新做不是补齐」**，并写进了 commit message（「双端皆然，iOS 同缺，另开单」）。

实际上同一个 bug 三天前就被同事**双端修完了**（`07458e886`，12 文件 +510 行）。整套接线做了第二遍，
错误结论还进了 commit message。真相是 cherry-pick 撞冲突才暴露的。

## Context

- 2026-08-17，Loopit RN（`/Users/buyi/yongyue/leap_loopit_rn`），native-im 模块。
- 工作分支 `release/1.3.35-fix` 是 **8-14 从 `b753a4360` 切出**的，之后上游 `origin/release/1.3.35`
  又推了 5 个 commit（含 `07458e886`），这条分支一个都没跟。
- 本地 `origin/release/1.3.35` 这个 remote-tracking ref **停在 8-14 的快照**，整场调查没执行过 `git fetch`。
- 上游进 `dev` 走的是 **PR squash**（`119d7ba7e Release/1.3.35 (#900)`，75 commits 压成 1 个）。

## Root Cause

三层叠加，每层单独都不致命，叠起来让「充分取证」失效：

1. **工作分支落后上游**：`git log`/`git branch --contains`/历史版本遍历，视角全被钉死在这条旧线上。
   在这条线上，「从来没做过」**字面为真**。
2. **remote-tracking ref 是快照不是实时**：`git show origin/release/1.3.35:<file>` 读的是**上次 fetch 时**的内容。
   不 fetch，`origin/*` 就是个过期缓存——但它长得跟「远端真相」一模一样，毫无提示。
3. **squash 合并抹掉 commit 身份**：`git log --all -S "OutgoingSendIndicator" -- <file>` 只能搜到
   `119d7ba7e Release/1.3.35 (#900)` 这个 squash 点，原始 commit `07458e886` **不在任何可达历史里**。
   按 commit 身份判「有没有这个改动」在 squash 仓库里必然漏。

## Fix

调查一开始就做，不要留到结论前：

```bash
git fetch origin                       # 第一步，不是最后一步

# 「当前分支缺什么」——上游必须是 fetch 后的 origin/*
git log --oneline <本分支>..origin/<上游分支>
git log --oneline origin/<上游分支>..<本分支>   # 反向：本分支独有（会不会丢）

# squash 仓库里判「有没有这个改动」= 按内容判，不按 commit 身份判
git show <ref>:<file> | grep -c "<关键符号>"
git for-each-ref --format='%(refname:short)' refs/heads refs/remotes | while read b; do
  n=$(git show "$b:<file>" 2>/dev/null | grep -c "<关键符号>"); [ "${n:-0}" -gt 0 ] && echo "$b ($n)"
done

# 找到含改动的 ref 后，再在那条 ref 上定位真正的 commit
git log --format='%h|%an|%ad|%s' --date=short -S "<关键符号>" origin/<上游分支> -- <file>

# PR 元信息（谁、哪条 head、几个 commit、squash 与否）
gh pr view <N> --json headRefName,author,mergedAt,commits
git log -1 --format='parents=%p' <squash-sha>   # 单父 = squash/rebase 合入
```

## Verification

- 本次实测：fetch 前 `git show origin/release/1.3.35:<GameCardMessageViewHolder.kt> | grep -c OutgoingSendIndicator`
  → `0`；`git fetch origin` 后同一条命令 → `2`。**同一条命令、同一个 ref、结论相反**，这就是坑的全貌。
- `gh pr view 900` → `{"author":"lizelu","commitCount":75,"head":"release/1.3.35"}`，
  `git log -1 --format='parents=%p' 119d7ba7e` 只有一个父 → 确认 squash。

## Prevention

- **调查开头 fetch**。中途才 fetch 等于前面读过的全部要复核，成本更高。
- **结论带作用域**：写「在 `<ref>` @ `<日期>` 上没有」，不写「从来没有」。这句话进 commit message / 文档时同样带上。
- **发现自己在落后 N 个 commit 的分支上 → 先决策再开工**：跟上游，还是明确接受偏离。别默认继续。
- **内容搬走后删掉 stale 分支**。本地 `release/1.3.x-fix` / `-bugfix` 这类残留是下一次误当基线的头号候选
  （删前四查：远端有无同名 / 独有 commit 列表 / 内容是否已在目标分支 / 记下 SHA 供 reflog 恢复）。
- **cherry-pick 冲突是信号不是噪音**：冲突 = 对面独立改过同一处。先做三路对账（`git show :1:` base / `:2:` ours /
  `:3:` theirs）列出**对方独有的行为**再选边。本次差点把对方独有的「整卡点击热区从整行收窄到卡片本体」
  直接覆盖掉——功能等价的两份实现里，藏着一条只有一侧有的行为改动。
- 相邻卡片：[Merge 双侧平行演进要语义并集](2026-08-loopit-merge-parallel-evolution-semantic-union.md)、
  [工作区混入别人未提交 WIP](2026-06-git-working-tree-foreign-wip-commit-scope.md)。

## Keywords

git fetch, remote-tracking ref 过期, origin/* 是快照, 旧工作分支, 分支落后上游, squash merge 丢 commit 身份,
git log -S 搜不到, 按内容判不按 commit 身份判, cherry-pick 冲突 三路对账, git show :1: :2: :3:,
重复劳动, 结论作用域, gh pr view, 单父提交判 squash, stale 分支清理, git branch -D 前四查, reflog 恢复
