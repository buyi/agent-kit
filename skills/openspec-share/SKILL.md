---
name: openspec-share
description: Use when an OpenSpec change needs to reach something outside this session - a code-review bot, a teammate, a PR description. Publishes the change's proposal/design/specs/tasks as a secret Gist (machine-fetchable raw URLs) and/or a Claude Artifact (human-readable page).
---

# 把 OpenSpec 变更发出去

OpenSpec 的内容默认只活在工作区里。审查机器人吃的是 PR，队友看的是链接，
两者都够不到未跟踪的 `openspec/` 目录。这个 skill 负责把它送出去。

## 先判断该走哪条路

| 接收方 | 走哪条 | 为什么 |
| --- | --- | --- |
| 吃 PR 的审查机器人 | **提交进 git** | 一劳永逸，还能让「改代码不改 spec」在 diff 里露出来 |
| 只能 `curl` 的外部机器人 | **Gist** | raw URL 免登录可取 |
| 人（队友 / 评审 / 自己回看） | **Artifact** | 排版可读，带导航 |

**先问接收方是不是吃 PR 的。** 是的话优先建议提交进 git —— Gist 会和代码脱钩，
改了代码不重发就是过期规格，比没有更危险。

## 一、Gist

### 发布前必做：扫敏感内容

Gist 一旦有 URL 就等于对外，**发之前必须扫**：

```bash
grep -rioE "app_key[\"': ]+[a-f0-9]{16,}|token[\"': ]+[A-Za-z0-9_-]{20,}|password|Bearer [A-Za-z0-9]|-----BEGIN" \
  openspec/changes/<change>/
```

有命中就**停下来问用户**，不要自行判断「这个应该不算敏感」。

同时列出会随之公开的内部标识（广告位 ID、中介组 ID、后台 appId 之类），
让用户知道自己在公开什么：

```bash
grep -rhoE "ca-app-pub-[0-9]+[/~][0-9]+|[a-f0-9]{32}" openspec/changes/<change>/ | sort -u
```

### 一定要用 secret gist

`gh gist create` 默认就是 secret（不加 `--public`）。**不要加 `--public`** ——
secret gist 不被索引、不可搜索，但 raw URL 依然免登录可取，正是机器人要的。

### 四份 spec 会撞名

OpenSpec 的规格文件全叫 `spec.md`，直接传会在 gist 里互相覆盖。
必须先拷到临时目录改成带序号和能力名的文件名：

```bash
B=openspec/changes/<change>
T=$(mktemp -d)
cp $B/proposal.md $T/01-proposal.md
cp $B/design.md   $T/02-design.md
i=3
for s in $B/specs/*/*/spec.md; do
  cap=$(basename $(dirname "$s"))
  cp "$s" "$T/$(printf '%02d' $i)-spec-$cap.md"; i=$((i+1))
done
cp $B/tasks.md $T/07-tasks.md

gh gist create --desc "openspec: <change> (<一句话说明>)" $T/*.md
```

序号前缀让 gist 页面按阅读顺序排列（gist 按文件名排序）。

### 验证机器人真的能取到

发完**必须**用匿名请求验一次，别假设它能读：

```bash
curl -s -o /dev/null -w "HTTP %{http_code}  %{size_download} bytes\n" \
  "https://gist.githubusercontent.com/<user>/<gist-id>/raw/02-design.md"
```

200 且字节数合理才算成功。然后把**每个文件的 raw URL** 都列给用户 ——
机器人通常需要逐个 fetch，只给 gist 主页 URL 它拿到的是 HTML。

### 更新已有 gist

代码改了规格也改了，**重发新 gist 会留下一个过期链接在外面**。改用更新：

```bash
gh gist edit <gist-id> --add $T/02-design.md
```

## 二、Artifact

给人看的时候用。OpenSpec 是 Markdown，但 artifact 要 HTML —— 
**按 `artifact-design` 的要求做一次设计**，不要偷懒直接发 .md。

七份文档放一页，左侧做锚点导航（文件名当副标题），每份文档一个卡片。
仓库里没有 markdown 转换器时，写个最小转换器即可 ——
这些文档只用到标题、列表、表格、围栏代码块、加粗、引用。

## 三、给机器人的提示词

光给链接不够。**规格里已经记录、并且已拍板接受的偏离，不说清楚机器人会当成 bug 报上来。**

提示词模板：

```
以下是本次变更的规格与设计决策：
<raw URLs>

请对照 <PR / diff>，只报告「代码与规格不一致」的地方。
design.md 中已明确记录并接受的偏离不算问题。
```

发之前先读一遍 design 的 Decisions，把**已接受的偏离**在提示词里点名
（比如「D15 记录的两处契约偏离已拍板接受」），能省掉一轮无效 finding。

## 常见坑

- **Claude Artifact 链接喂不了机器人** —— 默认私有，且打开需要 claude.ai 登录态。
  外部机器人没有 cookie，拉不到。它只适合给人。
- **`openspec/` 常常是未跟踪的** —— 发链接之前先 `git status` 看一眼，
  如果它根本没进版本控制，先跟用户确认这是有意的还是遗漏。
- **一个仓库可能有多个 change** —— 只发用户点名的那个，别把整个 `openspec/` 打包出去。
