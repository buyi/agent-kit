---
description: 运行单次 Maestro UI 测试并报告结果
---

# /maestro-test - 运行单次测试

执行 Maestro UI 测试并收集完整日志，供后续分析修复。

## 1. 准备工作

```bash
# 创建输出目录
mkdir -p test/output

# 设置时间戳
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
OUTPUT_DIR="test/output/$TIMESTAMP"
mkdir -p "$OUTPUT_DIR"
```

## 2. 启动应用 (MIUI 兼容)

```bash
# MIUI 系统需要用 adb 启动应用
adb shell am start -n com.seedleap.loopitapp/.MainActivity
sleep 3
```

## 3. 运行测试并收集日志

```bash
# 运行测试，输出详细日志
maestro test .maestro/flows/core/tab-navigation-intl-v2.yaml \
  --format junit \
  --output "$OUTPUT_DIR/junit.xml" \
  2>&1 | tee "$OUTPUT_DIR/maestro.log"

# 保存退出码
TEST_EXIT_CODE=$?
```

## 4. 收集诊断信息

无论成功失败，都收集以下信息：

```bash
# 截图
adb exec-out screencap -p > "$OUTPUT_DIR/screen.png"

# UI 层级
adb shell uiautomator dump /sdcard/ui.xml
adb pull /sdcard/ui.xml "$OUTPUT_DIR/hierarchy.xml"

# 应用日志
adb logcat -d -t 100 | grep -i "loopit\|seedleap\|error\|exception" > "$OUTPUT_DIR/app.log"
```

## 5. 生成报告

创建 `$OUTPUT_DIR/report.md`:

```markdown
# Maestro 测试报告

**时间**: {timestamp}
**状态**: ✅ 通过 / ❌ 失败
**退出码**: {exit_code}

## 测试日志

\`\`\`
{maestro.log 内容}
\`\`\`

## 截图

![screen](screen.png)

## UI 层级摘要

\`\`\`xml
{hierarchy.xml 关键部分}
\`\`\`

## 应用日志

\`\`\`
{app.log 内容}
\`\`\`
```

## 6. 失败时触发修复

如果测试失败 (`TEST_EXIT_CODE != 0`)：

1. 读取完整报告
2. 调用 `/maestro-fix` 进行自动修复
3. 修复后重新运行测试验证

## 输出文件

```
test/output/{timestamp}/
├── maestro.log      # Maestro 完整日志
├── junit.xml        # JUnit 格式报告
├── screen.png       # 失败时截图
├── hierarchy.xml    # UI 层级
├── app.log          # 应用日志
└── report.md        # 汇总报告
```
