---
name: read-pr-intent-first
description: Use at the very start of reviewing a PR, merge request, diff, branch, or another author's code changes — of any size, before commenting on the code. Also when authoring a PR that a human, Claude Code, or Codex will later review. 代码审查 / code review 前置动作。
---

# Read PR Intent First

## Overview

The first action of any code review is to read the PR's **intent**, not the diff. The intent says *what the change is for*; the code only shows *how*. Judging "how" without knowing "what for" produces shallow, misdirected review.

## When to use

- Asked to review / 审查 a PR, MR, diff, branch, or someone's changes — **any size**
- About to open a diff and start commenting
- Authoring a PR that CC / Codex / a human will later review

## The rule — reviewing

**Before reading any code, read the PR intent and confirm it states all three:**

1. **要解决什么问题** — what problem this PR mainly solves
2. **具体做了什么** — what was actually done
3. **改在哪个方向** — in which area / direction the change was made

Then review the code **against** that intent:

- Does the diff actually solve #1?
- Is #2 exactly what the diff shows — nothing more, nothing less?
- Is #3 the right direction, or did it drift?

## If the intent is missing or unclear

**Do not start reviewing the code.** Surface it first: tell the author (or state in the review) that the intent is absent, and request the 3 points above. **A missing or unclear intent is itself the first review finding** — not something to infer past.

## The rule — authoring a PR

When you generate a PR, write the intent up front covering the same 3 points, clearly enough that a reviewer needs nothing else to know what to check the code against.

## Red flags — you're skipping this

- Opened the diff / started commenting before reading the description
- "The change is small, I'll just read the code"
- "I can infer the intent from the diff"

→ Stop. Read (or request) the intent first, then review against it.
