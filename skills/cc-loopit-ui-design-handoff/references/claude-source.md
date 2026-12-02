---
name: ui-design-handoff
description: 视觉验收 + 双平台截图 + 录像 + 飞书推送给设计师。手动触发命中视觉验收/设计验收/发设计师/给设计/还原度达标/通过验收/handoff/visual acceptance/send to designer 等关键词；自动触发由 ui-fidelity-check 评分 ≥96% 时链入。判断不准就触发。
---

# UI 设计交付

## 流程（11 步）

1. **环境检查** — `bash scripts/preflight.sh`（CLI / iOS / Android / lark-cli profile / chat_id）。退出 1 必停。
2. **选模拟器**（避免打扰用户）：
   ```bash
   IOS_UDID=$(bash scripts/pick-ios-simulator.sh)
   AND_DEV=$(bash scripts/pick-android-device.sh || true)
   ```
   优先级：跑 Loopit 的 → 空闲 → boot 备用机 → **退 2 必问用户**，绝不抢用 busy 设备。
3. **装 dev build** — `bash scripts/install-dev-build.sh ios --skip-if-installed`（同理 android）。
4. **产物目录** — `HANDOFF_DIR=/tmp/handoff/<C>-$(date +%Y%m%d-%H%M%S)`，系统 tmp 不入 git。
5. **跑 ui-fidelity-check** — 拿评分 + `report.md` 写 `$HANDOFF_DIR/`。
6. **提炼需求** — 会话 > `git log $(git merge-base HEAD main)..HEAD --format=%s` > 路径推断。≤30 字写 `requirement.txt`。
7. **决定采集粒度**：

   | 模式 | 触发 | 设计 | 实现 |
   |---|---|---|---|
   | A 整体 | ≥3 文件 / 整页改 | 1 张 frame（SVG 优先） | 1 张大截图 |
   | B 细节 | ❌/⚠️ ≤3 单元素错 | 每错 1 张 SVG | 每错 1 张裁剪 |
   | C 全状态（默认）| 多交互态都对 | 每态 1 张 | 每态 1 张 |

   **SVG 优先**：矢量节点必导 SVG 不导 PNG（清晰、文件小一个数量级）。

8. **采集设计稿** — Figma MCP `get_design_context` 拿 asset URL → `curl` 落 `design/`。整 frame 不是单一 vector node 时回退 `get_screenshot` PNG @3x。
9. **采集实现** — iOS `xcrun simctl screenshot` + `crop-by-label.sh`，Android `adb screencap`，分别落 `impl/{ios,android}/`。录像 `record-interaction.sh` → `video/{ios,android}.mp4`。
10. **打 zip** — `lark-push.sh` 自动做。
11. **飞书推送**（评分 ≥96% 才走）— `bash scripts/lark-push.sh $HANDOFF_DIR`。卡片三段：**需求** / **自动化验收报告**（评分 + ❌⚠️✅ + 模式 + 截图数） / **验收报告产物**（zip 附件）。

## 纪律

- **<96% 不自动发**；手动模式可放宽到 ≥90%。
- 找不到 Figma 引用就停，不猜 nodeId。
- 设备 busy / 目标 UI 不在前台 → 停，先问用户。
- Android 缺设备 → 跳过该平台不阻塞 iOS。
- 推送失败保留本地 zip，给原始错误。
- **不在本 Skill 改 UI**；修代码归 ui-fidelity-check 的 auto-fix。
