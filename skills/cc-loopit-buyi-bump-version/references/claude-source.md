---
description: 升级 Loopit 项目版本号和构建号
---

# 版本升级

升级项目版本号（version）和构建号（buildNumber/versionCode）。

## 参数

用户会提供目标版本号，例如 `1.2.20`。如果未提供，读取当前版本并 patch +1。
构建号默认 +1，除非用户指定。

## 需要更新的文件清单

| 文件 | 字段 | 说明 |
|------|------|------|
| `app.json` | `expo.version` | 主版本号 |
| `app.json` | `expo.runtimeVersion` | Expo runtime 版本 |
| `app.json` | `expo.ios.buildNumber` | iOS 构建号（字符串） |
| `app.json` | `expo.android.versionCode` | Android 构建号（整数） |
| `android/app/build.gradle` | `versionName` | Android 版本名 |
| `android/app/src/main/res/values/strings.xml` | `expo_runtime_version` | Expo runtime 版本 |
| `ios/leaprn/Info.plist` | `CFBundleShortVersionString` | iOS 显示版本 |
| `ios/leaprn/Info.plist` | `CFBundleVersion` | iOS 构建号 |
| `ios/leaprn/Supporting/Expo.plist` | `EXRuntimeVersion` | Expo runtime 版本 |

## 执行步骤

1. 读取当前版本：`grep "version" app.json` 获取当前 version、buildNumber、versionCode
2. 计算新版本号和构建号
3. 用 `sed -i ''` 批量替换所有文件中的旧版本号为新版本号
4. 构建号分别处理：iOS buildNumber 和 CFBundleVersion 是字符串，Android versionCode 是整数
5. 验证：grep 确认所有文件已更新，不存在旧版本号残留
6. 展示变更摘要表格

## 注意事项

- `package.json` 的 version 是 `1.0.0`，不属于 app 版本体系，不要修改
- `package-lock.json` 不需要修改
- `2.txt` 是临时文件，不需要修改
- iOS buildNumber 和 CFBundleVersion 保持一致
- 不要自动 commit，等用户确认后再提交
