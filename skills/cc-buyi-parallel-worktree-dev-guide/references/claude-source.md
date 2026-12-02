---
name: parallel-worktree-dev
description: Use when starting parallel development tasks — simultaneously fixing bugs on one branch and developing features on another, using git worktrees to keep workspaces isolated. Triggers on keywords like "parallel", "同时开发", "修 bug 同时做功能", "两个任务并行", "worktree".
---

# Parallel Worktree Development

## Overview

Run two Claude Code sessions simultaneously — one for bugfix, one for feature — each in its own isolated git worktree. Shared `.git`, independent working directories, no interference.

**Announce at start:** "I'm using the parallel-worktree-dev skill to set up parallel workspaces."

## Project Conventions (Loopit RN)

| Setting | Value |
|---------|-------|
| Worktree directory | `.worktrees/<branch-name>/` |
| Base branch | `origin/dev` |
| Bugfix prefix | `bugfix/` |
| Feature prefix | `feature/` |
| Git ignored | `.worktrees/` already in `.gitignore` |

## Setup Workflow

### Step 1 — Create Worktrees

```bash
# Fetch latest dev
git fetch origin dev

# Bugfix worktree (from current branch if already on bugfix/*, else from dev)
git worktree add .worktrees/<bugfix-branch> -b <bugfix-branch> origin/dev

# Feature worktree (always from dev)
git worktree add .worktrees/<feature-branch> -b <feature-branch> origin/dev
```

### Step 2 — Install Dependencies

```bash
cd .worktrees/<branch-name>
npm install
```

### Step 3 — Open Two Sessions

Open two Claude Code terminals:

```
Terminal A → cd .worktrees/<bugfix-branch>   # 专注修 bug
Terminal B → cd .worktrees/<feature-branch>   # 专注开发功能
```

Each session works independently with no branch switching needed.

## Daily Operations

### List Active Worktrees
```bash
git worktree list
```

### Sync a Worktree with Latest dev
```bash
cd .worktrees/<branch>
git fetch origin dev
git rebase origin/dev
```

### Clean Up After Merging
```bash
# Remove worktree directory
git worktree remove .worktrees/<branch>

# Delete local branch
git branch -d <branch>
```

## Branch Naming Quick Reference

| Task | Branch Name |
|------|------------|
| Crash fix | `bugfix/fix_crash` |
| Queue feature | `feature/add_queue` |
| UI hotfix | `bugfix/hotfix_nav_bar` |
| New screen | `feature/profile_redesign` |

## Common Mistakes

| Mistake | Fix |
|---------|-----|
| Creating feature from current bugfix branch | Always use `origin/dev` as base |
| Running `npm install` in main dir, not worktree | `cd .worktrees/<branch>` first |
| Committing from wrong worktree | Check `git branch` before committing |
| Forgetting to clean up stale worktrees | Run `git worktree list` regularly |

## Quick Setup (One Command)

```bash
BUGFIX=bugfix/fix_xxx FEATURE=feature/add_xxx && \
  git fetch origin dev && \
  git worktree add .worktrees/$BUGFIX -b $BUGFIX origin/dev && \
  git worktree add .worktrees/$FEATURE -b $FEATURE origin/dev && \
  echo "Worktrees ready:" && git worktree list
```
