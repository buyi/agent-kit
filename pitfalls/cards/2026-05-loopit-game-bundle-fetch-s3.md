# Loopit share 游戏 bundle 抓取（S3 profile / 路径反推 / UUID 截断）

## Symptom

想从 S3 把某个 `share.loopit.me/game/<id>` 游戏的构建产物抓下来分析，常见卡点：
- `aws s3 ls/sync` 用错 profile → 空结果或 AccessDenied。
- 不知道 org_id / run_id，无法拼出 S3 路径。
- 从截图/表格抄来的 game-id 抓取 404。

## Context

- 2026-05-29，排查 16+ 个 Loopit 问题游戏，需批量抓 dist bundle。
- bucket：`s3://leap-workspace-shared-prod`，路径 `code/data/<org>/<game-id>/<run>/workspace/dist/`。

## Root Cause

1. 该 bucket 只能用 **`default`** profile 访问；`aws-cn`（中国区）访问不到 → 静默空结果。
2. S3 路径含 `<org>` 和 `<run>`，光有 game-id 拼不出来；需先调 `project_share` API 拿 `index_url` 反推。
3. `index_url` 里只含 `<game-id>/<run>`；`<org>` 要从 API 返回的 `front_cover`/`author_avatar_url` 路径里取，且有**两种格式**：老版 `code/data/<org>/<gid>/`、新版 `users/loopit/<org>/...`（同一个 org 数字）。只匹配一种会 derive 失败。
4. 截图里 UUID 第一段常被裁成 7 位（应 8 位）→ `project_share` 返回 `{"code":404}`。

## Fix

固定链路（脚本：`~/.claude/skills/loopit-game-triage/fetch-game.sh`）：

```bash
# 1) 拿 index_url
curl -sS "https://api.loopit.me/api/v1/game/project_share?project_id=$GID" -H 'accept: application/json'
# 2) index_url: https://cdn-cf.loopit.me/public/game/<gid>/<run>/workspace/dist/index.html
RUN_ID=<从 index_url 取>
# 3) org_id：先 code/data/<org>/<gid>/，回退 users/loopit/<org>/
ORG_ID=<从 META 的 front_cover/avatar 取>
# 4) sync（profile 必须 default）
aws s3 sync "s3://leap-workspace-shared-prod/code/data/$ORG_ID/$GID/$RUN_ID/workspace/dist/" ./out/ --profile default
```

## Verification

`fetch-game.sh <id>` 成功输出 `index.html` + `assets/index-*.js` + `meta.json`；`project_share` 返回 `"code":0` 且含 `index_url`。

## Prevention

- 抓 Loopit 游戏一律走 `loopit-game-triage` skill 的 `fetch-game.sh`，已内置 profile=default + org 双格式回退。
- 抄 game-id 先验证是完整 UUID（`[0-9a-f]{8}-{4}-{4}-{4}-{12}`），404 先怀疑 ID 掉字符。

## Keywords

loopit share game S3 leap-workspace-shared-prod aws profile default aws-cn project_share index_url org_id run_id code/data users/loopit UUID 404 fetch-game.sh
