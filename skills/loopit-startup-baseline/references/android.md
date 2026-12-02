# Android 平台操作约束

## 已有实测依据

2026-09-17 的 release/1.3.44 生产诊断包已完成桌面图标到首页实测。详情引用 Case SOP 中的外部证据目录；不复制证据到技能库。

当时目标分支已有 `DATA_REPORT_LOG=true`，可开启脱敏业务日志；`DATA_REPORT_PANEL_VISIBLE=false` 避免浮层干扰。这些开关必须在目标提交重新核对，不能假定每个版本均有效。

历史采用 `:app:assembleProdRelease`、生产后端与内置 Hermes bundle，固定 OTA；构建类型 release 与签名证书类型是不同事实。诊断日志与 OTA 变化要写入 build manifest，不宣称与线上包性能完全等同。

## 采集方式

1. 明确 `adb -s <serial>` 与目标包；安装前校验已有版本、签名和授权，安装后再核实。
2. 读取包 UID，在点击前启动 UID 过滤的 logcat。采用设备 epoch 时间；App 的 main/system/crash/events 全等级全标签，另收 system/crash/events 系统流。以当前 `adb logcat --help` 确认参数支持；不要等 PID 出现后才开采集。
3. stderr/退出状态/截断等单独记账，逐行脱敏后落盘。系统流不含其他 UID 的 main 时，要明确可能遗漏 WebView 等进程；不要称全设备全 buffer。
4. 桌面截图和录屏先于真实点击；不同 launcher 使用现场观察，不硬编码 MIUI 组件或坐标。
5. 从实际 MAIN/LAUNCHER 与原生启动日志中取设备 T0，关联 JS/auth/首页事件；缺失事件写 unknown，不补造时间。

## 不要机械复制历史环境补救

历史 worktree 曾遇 Reanimated/Worklets 生成产物路径不匹配，局部产物链接只适用于当时依赖与构建输出。不是标准准备步骤，不能复制固定 CMake hash/旧二进制到新构建。

原型 `capture-startup-baseline.mjs` 绑定本地 redactor 和工具路径；复用前逐项读脚本、确认路径/脱敏/路由/清理/记录时限。不能把脚本退出 0 当成首页通过，也不能称它为正式 Case Runner。
