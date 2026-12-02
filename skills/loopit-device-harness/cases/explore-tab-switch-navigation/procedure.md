# Explore Tab 切换验收交接

目标分支为 `feat/explore-tab-switch-navigation`。目标平台为 Android 和 iOS 模拟器。执行前确认工作副本路径、任务归属、分支及提交 SHA，读取仓库规则和该分支的 OpenSpec。按确认后的验收条件编写或选用本场景的 case.json，明确对照组、实验组、分流方式、重置条件和可观察结果。

1. 在每个平台确认构建、设备、账号和实验分组。按 case 定义的重置边界分别跑对照组和实验组。每次执行单独开启证据窗口。
2. 核对导航布局、Tab 切换手势的生效区域和边界、Home/Multiplayer 点击、Following 提醒和状态恢复。每一项预期以确认后的 OpenSpec 为准。
3. 采集操作前后截图和本轮日志。若断言涉及请求或分流，附上对应 API 网络证据。记录证据 ID、设备和构建身份，保留失败尝试。
4. 用 `scripts/verify.py evaluate CASE.json TRACE.json --out REPORT.json` 生成报告。按平台与实验组分别汇报结果，并附证据引用。缺少工具、用例或可复核证据时报告缺口。

工作副本由执行端确认。此交接材料供具备仓库和设备工具的会话执行。
