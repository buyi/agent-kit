# lark-cli 操作飞书 wiki/sheet：先 get_node 解析 + 分批授权 scope

## Symptom

- 拿到 `xxx.feishu.cn/wiki/<token>` 想读写表格，直接当 sheet token 用 → 失败。
- `lark-cli sheets +info/+read` 反复报 `missing required scope` / `User not authorized: required scope ...`，一次授权后换个操作又缺另一个 scope。
- `sheets +read --range "A1:H30"` 报 `requires --sheet-id or a <sheetId>! prefix`。

## Context

- 2026-05-29，往飞书「审核中台case收集」表回填数据，并把 md 建成飞书文档。
- wiki 链接背后是 sheet；user 身份操作。

## Root Cause

1. **wiki 链接 ≠ 业务 token**：`/wiki/<token>` 背后可能是 sheet/docx/bitable。必须先 `wiki spaces get_node` 拿 `obj_type` + `obj_token`，再按类型用对应 API。
2. **scope 分散且需逐个授权**：sheet 三件事各要不同 scope，且 user 身份必须 `auth login` 增量授权：
   - 读单元格：`sheets:spreadsheet:read`
   - 写单元格：`sheets:spreadsheet:write_only`
   - 取 sheet_id（`+info`）：`sheets:spreadsheet.meta:read`
   建文档另需 docx 域 scope。
3. `+read` 必须带 `--sheet-id` 或 `sheetId!` 前缀；sheet_id 又要先 `+info`（需 meta:read）。

## Fix

```bash
# 1) 解析 wiki 节点
lark-cli wiki spaces get_node --params '{"token":"<wiki_token>"}' --as user   # 取 obj_type / obj_token

# 2) 一次把 sheet 三个 scope 都授权（user 身份，后台阻塞出验证链接）
lark-cli auth login --scope "sheets:spreadsheet:read sheets:spreadsheet:write_only sheets:spreadsheet.meta:read"

# 3) 取 sheet_id → 读 → 写
lark-cli sheets +info  --url "https://host/sheets/<obj_token>" --as user
lark-cli sheets +read  --url ... --range "<sheetId>!A2:A22" --as user
lark-cli sheets +write --url ... --sheet-id "<sheetId>" --range "D3:D19" --values "$(cat vals.json)" --as user

# 4) md→docx 后挂到 wiki 节点下
lark-cli wiki +move --obj-type docx --obj-token <docId> --target-space-id <sid> --target-parent-token <node> --as user
```

## Verification

`get_node` 返回 `obj_type:"sheet"`；`+write` 返回 `"updatedCells": N`；`wiki +move` 返回 `status_msg":"success"` + 新 `wiki_token`。

## Prevention

- 见到 `/wiki/` 链接，**先 get_node**，别直接当 file_token。
- 上手 sheet 前一次性把 read + write_only + meta:read 三个 scope 授全，省得来回补授权。
- `--values` 传含反引号/中文的 JSON 时，先写文件，必要时用 Python subprocess 传（见 [shell 反引号卡](2026-05-shell-backtick-markdown-cli.md)）。

## Keywords

lark-cli 飞书 wiki get_node obj_type sheet docx bitable sheets +info +read +write missing scope sheets:spreadsheet:read write_only meta:read auth login --sheet-id wiki +move 授权
