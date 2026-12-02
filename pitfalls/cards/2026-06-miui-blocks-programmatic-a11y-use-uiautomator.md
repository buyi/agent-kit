# MIUI 拦程序化开第三方无障碍 → UI 自动化工具读不到层级，改用 uiautomator

## Symptom

在小米/MIUI 真机上用 auto-mobile（或任何依赖 AccessibilityService 的 UI 自动化工具）`observe`，返回：

```
"viewHierarchy": { "error": "Failed to retrieve view hierarchy from accessibility service" }
"accessibilityState": { "enabled": true, "service": "unknown" }
elements: 全空
```

但 `adb shell uiautomator dump` 能正常拿到完整层级（bounds/text/content-desc）。

## Context

- 设备：小米 M2104K10AC / MIUI Android 13。
- auto-mobile 的控制 APK（`dev.jasonpearson.automobile.ctrlproxy`）已装，但 `settings get secure enabled_accessibility_services` 里**只有系统自带的 AccessibilityMenu，没有它的服务**——尽管 observe 时它尝试过 `enableService`。

## Root Cause

MIUI 对无障碍权限管得极严：`settings put secure enabled_accessibility_services` 要么不生效、要么被回滚，必须人在 设置→无障碍 手动开 + 过安全确认。所以第三方工具的无障碍服务**没真正 bind**，读层级失败。

而 `uiautomator dump` 走的是 **UiAutomation**（shell/instrumentation 特权通道），不依赖"第三方无障碍服务"这条路，MIUI 拦不了它。

> 叠加因素：若同时跑在 instrumentation 下，instrumentation 的 UiAutomation 默认会压制（suppress）第三方无障碍服务——就算 MIUI 放行也可能再挡一道。

## Fix

不用 auto-mobile 的元素 API，改用 uiautomator 自己做元素驱动（本质一样是按 text/desc 找，只换了能用的引擎）：

```bash
adb shell uiautomator dump /sdcard/u.xml
adb shell cat /sdcard/u.xml | tr '>' '\n' | grep -m1 'text="bob"' \
  | grep -oE 'bounds="\[[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+\]"'   # 解析算中心点
adb shell input tap <cx> <cy>
```

或换非 MIUI 设备 / 模拟器（Pixel），auto-mobile 的 a11y 能正常开。

## Verification

`uiautomator dump` 能出层级且 tap 命中 = 通；auto-mobile observe 仍报 a11y 失败 = MIUI 限制确认。

## Prevention

MIUI/小米真机上做 UI 自动化，**默认不指望第三方无障碍工具**，直接走 uiautomator/UiAutomation。需要 auto-mobile 元素能力时换非 MIUI 设备。

## Keywords

MIUI, 小米, accessibility, 无障碍, auto-mobile, ctrlproxy, uiautomator, UiAutomation, Failed to retrieve view hierarchy, enabled_accessibility_services, 真机 UI 自动化
