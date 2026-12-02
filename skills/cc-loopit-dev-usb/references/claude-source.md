---
description: 启动 USB 真机调试 Metro（自动 adb reverse / iproxy 转发 8081）
allowed-tools: Bash
argument-hint: [--clear]
---

# 启动 USB 真机调试

执行 `bash scripts/dev-usb.sh $ARGUMENTS`。

## 行为约束（重要）

1. **必须用 `run_in_background: true` 启动**：脚本最后 `exec` 进 Metro dev server，是常驻进程，前台调用会卡住整个会话。
2. **启动后只汇报关键信息**：
   - 检测到的转发目标（Android / iOS / 都没有）
   - Metro 监听的 URL（含端口）
   - QR code 提示（让用户去终端看）
3. **不要做额外诊断**（设备列表、Metro 版本、依赖检查等）—— 脚本自己已经处理。
4. **不要解析 Metro 输出做总结** —— 直接告诉用户 Metro 已后台启动，请去终端看 QR code 与日志。

## 代理 / 端口

- 脚本会检测 `http_proxy`，未设置时打印警告但仍继续。
- 端口默认 8081，需要别的端口在 shell 里 `EXPO_PORT=19000 bash scripts/dev-usb.sh`。

## 失败处理

- 如果脚本启动后立刻 exit（Bash 工具返回 status != 0），把脚本 stderr 一字不漏贴给用户，不要猜原因。
