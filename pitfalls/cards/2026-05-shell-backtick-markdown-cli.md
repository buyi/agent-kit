# Markdown 含反引号经 "$(cat)" 传 CLI 被 shell 当命令执行

## Symptom

把一份含大量 ``` ` ``` 的 Markdown 文档通过 `--markdown "$(cat file.md)"` 之类方式传给 CLI（如 `lark-cli docs +create`）时，文档里的反引号片段被 bash 当成命令替换执行：报奇怪的 `command not found`、内容被截断/篡改、或卡住等待，文档内容残缺。

## Context

- 2026-05-29，用 `lark-cli docs +create --markdown "$(cat codegen-guidelines.md)"` 创建飞书文档。
- 该 md 含大量行内代码 `` `dpr={[1,2]}` ``、```` ```jsx ```` 代码块、`<video>`/`<Suspense>` 等。
- bash 双引号内 `$(...)` 与 `` `...` `` 都会触发命令替换；文档里的反引号成片，等于把文档内容当 shell 命令跑。

## Root Cause

bash 在**双引号**中仍解释 `` ` `` 反引号命令替换和 `$(...)`。`--markdown "$(cat file)"` 先把文件读进来，文件里的反引号再被二次求值。单引号能阻止，但单引号里无法用 `$(cat)`。

## Fix

用 **Python subprocess** 直接把文件内容作为参数传给 CLI，完全绕过 shell 解析：

```python
import subprocess
md = open("file.md").read()
# 可选：去掉与 title 重复的开头 H1
r = subprocess.run(
    ["lark-cli","docs","+create","--title","标题","--markdown", md, "--as","user"],
    capture_output=True, text=True)
print(r.stdout[-1500:]); print(r.stderr[-600:])
```

`subprocess.run([...])`（list 形式，非 `shell=True`）不经过 shell，参数原样传入，反引号/`$`/引号都安全。

## Verification

`r.stdout` 返回 `"ok": true` + `doc_url`；打开文档确认代码块/行内代码完整、无截断。

## Prevention

- 任何"把含代码/反引号/`$`/引号的多行文本传给 CLI 参数"的场景，**默认走 `subprocess.run([...])` 或写临时文件 + CLI 的 `--file` 选项**，不要用 `"$(cat)"`。
- 若必须用 shell，改用 here-doc 配合单引号定界符（`<<'EOF'`）写临时文件，再传文件路径。

## Keywords

bash 反引号 命令替换 command substitution markdown CLI lark-cli docs +create "$(cat)" subprocess shell=False 飞书文档 反引号被执行
