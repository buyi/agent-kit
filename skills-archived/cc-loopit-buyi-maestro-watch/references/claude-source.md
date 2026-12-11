---
description: 启动 Maestro 持续监控模式，自动检测并修复测试失败
---

# /maestro-watch - Maestro 自动修复监控

使用 Ralph Wiggum 技术启动持续测试循环，自动检测失败并修复代码。

## 启动命令

执行以下操作启动 Ralph Wiggum 循环：

```
/ralph-loop "运行 Maestro 测试并自动修复。

## 每次迭代执行：

1. 运行测试：./scripts/maestro-test-with-logs.sh
2. 如果通过，输出完成承诺
3. 如果失败：
   - 读取最新报告：ls -t test/output/ | head -1
   - 读取 test/output/{latest}/report.md
   - 读取 test/output/{latest}/screen.png 查看截图
   - 分析错误原因
   - 修复代码
   - 重新运行测试

## 完成条件

测试全部通过后输出：<promise>MAESTRO TESTS PASSED</promise>

" --completion-promise "MAESTRO TESTS PASSED" --max-iterations 10
```

## 工作流程

```
┌─────────────────┐
│   运行测试       │
│ maestro-test    │
└────────┬────────┘
         │
    ┌────┴────┐
    │         │
    ▼         ▼
 [通过]    [失败]
    │         │
    │         ▼
    │   ┌─────────────┐
    │   │ 读取报告     │
    │   │ report.md   │
    │   └──────┬──────┘
    │          │
    │          ▼
    │   ┌─────────────┐
    │   │ 查看截图     │
    │   │ screen.png  │
    │   └──────┬──────┘
    │          │
    │          ▼
    │   ┌─────────────┐
    │   │ 分析并修复   │
    │   │ Edit 代码   │
    │   └──────┬──────┘
    │          │
    │          ▼
    │   ┌─────────────┐
    │   │ Ralph 循环   │──────┐
    │   └─────────────┘      │
    │                        │
    ▼                        │
┌─────────────────┐          │
│ <promise>       │          │
│ TESTS PASSED    │          │
│ </promise>      │◄─────────┘
└─────────────────┘
```

## 输出目录

```
test/output/{timestamp}/
├── report.md        # 汇总报告
├── maestro.log      # Maestro 日志
├── screen.png       # 截图
├── hierarchy.xml    # UI 层级
└── app.log          # 应用日志
```

## 停止监控

- 测试通过后自动停止
- 达到最大迭代次数（默认 10 次）
- 使用 `/cancel-ralph` 手动停止

## 注意事项

1. **MIUI 兼容性**: 脚本已处理 MIUI 系统的启动问题
2. **构建环境**: 修改代码后需要重新构建应用才能生效
3. **日志分析**: 重点关注 report.md 中的错误信息和 screen.png 截图
