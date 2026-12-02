# RN dev「改动不生效」双坑：adb reverse 掉线 + Metro 固化 app.config extra

- **日期**：2026-07-29
- **项目**：leap_loopit_rn（通用于所有 RN/Expo dev-client + USB 真机工作流）
- **关键词**：adb reverse, 掉线, stale bundle, reload 无效, app.config.js, extra, dotenv, Metro 重启, expoConfig

## 症状
1. 连续改 JS 源码 + `curl localhost:8081/reload`，App 行为完全不变，像 bundle 没更新（本例：DeepLink 旁路逻辑改了两轮都"无效"）。
2. `.env.*` 新增的 `EXPO_PUBLIC_*` 变量，重新构建安装后 `Constants.expoConfig.extra` 里仍读不到（UI 一直显示"未配置"）。

## 根因
1. **USB 短暂掉线会清空 adb reverse 转发**（`adb: no devices` 闪过一次就中招）。App 连不上 Metro：reload 广播到不了设备，App 继续跑**内存里的旧 bundle**，且不报错——制造"改动无效"的假象。
2. **dev 包的 `expoConfig` 由 Metro 进程提供**：Metro 启动时评估一次 `app.config.js`（dotenv 注入发生在该进程），之后 env 文件再改，**必须重启 Metro** 才会反映到 extra；只重装 APK 没用（debug 包 JS/config 都来自 Metro）。

## 修复/验证
```bash
adb reverse tcp:8081 tcp:8081          # 掉线后必补
adb reverse --list                     # 确认转发在
lsof -ti :8081 | xargs kill && npx expo start   # env 变更后重启 Metro
adb shell am force-stop <pkg> && adb shell am start -n <pkg>/.MainActivity  # 冷启拉新 bundle
```
验证手段：`ps -o lstart -p $(lsof -ti :8081)` 看 Metro 启动时间是否晚于 env 修改时间。

## 预防
- 排障口诀：**改动不生效，先查供给链，再查代码**——① `adb reverse --list`；② Metro 启动时间 vs 配置修改时间；③ 冷启拉新 bundle；三步都过了才怀疑改错了地方。
- 后台起 Metro 别用 `| head -N` 截管道（SIGPIPE 会把进程带走或行为不明）。
