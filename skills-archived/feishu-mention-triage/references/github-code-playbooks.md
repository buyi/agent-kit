# GitHub 与跨仓代码只读核查手册

默认 GitHub 组织：`seedleap`（`gh` CLI 已认证 `buyi`，具备 `repo` / `read:org` 只读查询权限）。
**铁律**：查代码全程**只读**，严禁在用户主仓库 `/Users/buyi/yongyue/leap_loopit_rn` 上执行 `git checkout`、`git pull`、`git reset` 或修改工作区文件！

## 1. 常用仓库地图（按问题自动匹配）

| 领域 | GitHub 仓库 | 本机常见路径（如存在） |
| --- | --- | --- |
| **Loopit RN 客户端（主仓）** | `seedleap/leap_loopit_rn` | `/Users/buyi/yongyue/leap_loopit_rn` |
| **Loopit 业务后端主仓** | `seedleap/leap_server` | `/Users/buyi/yongyue/leap_server` |
| **推荐主控 / 实验服务** | `seedleap/leap-recsys-main-server`、`seedleap/leap-recsys-model-experiment` | —（用 `gh` 远端查） |
| **后管服务 / 广告平台 / IM** | `seedleap/loopit_admin`、`seedleap/ads_platform`、`seedleap/seedleap-im` | `/Users/buyi/yongyue/leap_admin` |
| **Playable / 玩法实验室 / SDK** | `seedleap/loopit-lab`、`seedleap/leap_lego`、`seedleap/carmack-agent` | `/Users/buyi/yongyue/leap_lego` |

## 2. 查客户端代码（不污染本地工作区）

优先区分问题问的是 **线上发布版 (`release/1.3.x`)**、**主干 (`origin/dev`)** 还是 **进行中的特性分支/PR**：

```bash
# 1) 查活跃 PR 列表（确认某需求在哪个分支/是否已合 dev）
gh pr list --repo seedleap/leap_loopit_rn --state all --search "<关键词>" --limit 10 \
  --json number,title,state,baseRefName,headRefName,mergedAt

# 2) 不切分支，直接只读检索/读取任意远端分支上的代码
REPO=/Users/buyi/yongyue/leap_loopit_rn
git -C "$REPO" grep -n "<关键词>" origin/dev -- src/ modules/
git -C "$REPO" show "origin/<branch>:<path/to/file>" | sed -n '1,120p'

# 3) 若某分支尚未 fetch 到本地，直接用 gh api 读远端文件内容
gh api "repos/seedleap/leap_loopit_rn/contents/<path/to/file>?ref=<branch_or_sha>" \
  --jq '.content' | base64 -d | sed -n '1,120p'
```

## 3. 跨仓查服务端 / 关联仓库（协议、分流、接口核对）

当问题涉及接口字段、AB 分流规则、服务端兜底逻辑、埋点上报契约或后端是否已上线时：

```bash
# 1) GitHub 跨仓全文代码搜索
gh search code --owner seedleap "<关键词>" --limit 15
gh search code --repo seedleap/leap_server "<关键词>" --limit 15

# 2) 查服务端最近 PR / 提交，确认后端是否已合主干
gh pr list --repo seedleap/leap_server --state all --search "<关键词>" --limit 10 \
  --json number,title,state,headRefName,mergedAt
gh api "repos/seedleap/leap_server/commits?per_page=10" --jq '.[] | "\(.sha[0:8]) \(.commit.committer.date) \(.commit.message | split("\n")[0])"'

# 3) 只读查看服务端具体文件（无需 clone）
gh api "repos/seedleap/leap_server/contents/<path>?ref=main" --jq '.content' | base64 -d
```

## 4. 代码结论核对清单

- 回答“支不支持 / 怎么做的”时，明确写出**核对的是哪条分支 / 哪个 PR / 是否已合入 `dev` 或 `release`**（不要把尚未合入特性分支的能力说成线上已生效）。
- 涉及端云协同时，分别写清客户端行为与服务端实际代码/状态；若服务端代码未找到对应实现，明确标注「服务端主干未查到对应改动，需后端同学确认发布分支」。
