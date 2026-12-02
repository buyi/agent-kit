# uiautomator dump 的属性顺序是 text 在 class 之前 → 「class…text」单正则永远匹配不上

## Symptom

`.workflow/dod.sh`（hello-ss 仓库，卡片 HELLO-1，2026-09-10）在真机验收最后一步报：

```
DOD FAIL: hello ss 不是 TextView
```

但同一脚本前一行 `grep -q 'text="hello ss"'` 已经通过，App 在设备上也确实显示了 TextView。

## Context

- 设备：小米 Android 13（serial `jrrk8thawg55rkqg`），`adb shell uiautomator dump /sdcard/hello-ss-ui.xml`
- 失败的判定行：

```bash
adb -s "$SERIAL" shell cat /sdcard/hello-ss-ui.xml \
  | grep -o 'class="android.widget.TextView"[^>]*text="hello ss"' | head -1 | grep -q .
```

- 实际 dump 里对应节点（`tr '>' '\n'` 后第 6 行）：

```
<node index="0" text="hello ss" resource-id="" class="android.widget.TextView" package="com.buyisure.helloss" content-desc="" ... bounds="[0,96][1080,2260]" /
```

## Root Cause

`AccessibilityNodeInfoDumper` 输出节点属性的固定顺序是
`index, text, resource-id, class, package, content-desc, checkable, …, bounds`。
**`text` 永远在 `class` 前面**，且 `[^>]*` 不能跨节点，所以「`class=…` 后面跟 `text=…`」这种正则在任何 Android 版本上都不可能命中。这不是 App 的问题，是判定脚本的属性顺序假设写反了。

## Fix

把顺序反过来，或者拆成两步在同一节点内判定：

```bash
# 方式 1：顺序对调
grep -o 'text="hello ss"[^>]*class="android.widget.TextView"'

# 方式 2：先切节点再双条件（对顺序不敏感，推荐）
tr '>' '\n' < ui.xml | grep 'text="hello ss"' | grep -q 'class="android.widget.TextView"'
```

Builder 纪律禁止改 `.workflow/`，所以本次由人工改脚本后重跑。

## Verification

修正后同一份 dump：`tr '>' '\n' | grep 'text="hello ss"' | grep -c 'class="android.widget.TextView"'` 输出 `1`。

## Prevention

- 写 uiautomator dump 断言时，**永远不要假设属性顺序**；按节点切分后做多条件 grep。
- 新写 DoD / 验收脚本先拿一份真实 dump 跑通再入库，避免「不可能通过」的检查项把整条流水线卡死。
- 另见 [MIUI 上只能用 uiautomator](2026-06-miui-blocks-programmatic-a11y-use-uiautomator.md) 与 [awk 处理 dump 的 LC_ALL 坑](2026-06-bash-var-multibyte-unbound-and-awk-uiautomator-lcall.md)。

## Keywords

uiautomator dump, AccessibilityNodeInfoDumper, 属性顺序, text before class, grep -o, [^>]*, DoD, dod.sh, hello-ss, HELLO-1, TextView 判定
