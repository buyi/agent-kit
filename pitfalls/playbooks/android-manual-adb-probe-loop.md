# Android 真机手动探测循环（不经 mini-agent 的 adb 直操手法）

> 2026-08-14 沉淀。适用：**探索性验证 / 单次取证 / 定位问题**——比写 mini-agent case 快一个数量级。
> 与 mini-agent 的分工：手动循环用于「探路、单发验证、抓证据」；跑通后要**可重复回归**的才固化成
> `.e2e/cases/*.json` 交给 mini-agent（它有 verified-fill/自愈/verdict/证据归档，手动循环没有）。

## 核心循环：dump → 解析 → 点击

```bash
# 1) dump 当前屏幕 a11y 树（XML 直出 stdout，不落设备文件）
adb exec-out uiautomator dump /dev/tty

# 2) python 正则抽 text/content-desc + bounds，人眼选目标
adb exec-out uiautomator dump /dev/tty 2>/dev/null | python3 -c "
import sys,re
s=sys.stdin.read()
for m in re.finditer(r'text=\"([^\"]*)\"[^>]*content-desc=\"([^\"]*)\"[^>]*bounds=\"(\[[^\"]*\])\"', s):
    t,d,b=m.groups()
    if (t or d) and len(t)<50: print(repr(t),'|',repr(d),'|',b)
"

# 3) bounds=[x1,y1][x2,y2] 取中心点 tap
adb shell input tap <cx> <cy>
```

要点：
- **每次点击前重新 dump**——键盘开合/页面滚动后旧坐标必陈旧（mini-agent 踩过的同一坑）。
- RN 页面 text 与 content-desc（=testID）都可能有值，两个都抽。
- 输出行数多时用 `sed -n`/`head` 截段，或按关键词过滤 hits。

## 输入与导航

```bash
adb shell input text "hello"          # 输入（先 tap 聚焦输入框；不支持中文/空格用 %s）
adb shell input keyevent KEYCODE_BACK # 返回 / 收键盘
adb shell input swipe x1 y1 x2 y2 300 # 滚动
```

## Deeplink 直达（省掉整条 UI 导航链）

```bash
adb shell am start -a android.intent.action.VIEW -d "leaprn://notifications/messages" com.seedleap.loopitapp
# 已验证可用路由：leaprn://profile（自己主页）、leaprn://search、leaprn://notifications/messages
# dev-client 重装/掉 launcher 后先灌 bundle：
adb shell am start -a android.intent.action.VIEW -d "com.seedleap.loopitapp://expo-development-client/?url=http%3A%2F%2Flocalhost%3A8081"
```

## a11y 树失明时（RN Modal/bottom sheet 常见）

RN 弹层（ProfileMoreMenu 行、确认弹窗按钮）经常**不在 a11y 树里**（整树只剩标题）。此时：

```bash
adb exec-out screencap -p > /tmp/x.png   # 截图人眼看
# Read 图片 → 按截图坐标换算 tap（注意展示缩放比，Read 会标 multiply 系数）
```

## 状态断言（比 UI 更硬的证据）

```bash
# logcat 锚点（先 adb logcat -c 清场，操作后 -d 拉取过滤）
adb logcat -c && <操作> && adb logcat -d | grep -E "LoopitIM.(Outbox|UI|Transport)"

# 直接拉 Room DB 到宿主机查（debuggable 包；-wal 必须一起拉否则丢最新写入）
adb exec-out run-as com.seedleap.loopitapp cat databases/loopit_im_<acctHash>.db > a.db
adb exec-out run-as com.seedleap.loopitapp cat databases/loopit_im_<acctHash>.db-wal > a.db-wal
sqlite3 a.db "SELECT ..."   # 设备上没有 sqlite3，必须拉到宿主机
```

## 已踩坑速查

| 坑 | 处置 |
|---|---|
| dump 只见 1 个节点 | RN 弹层 a11y 失明 → 走截图 |
| tap 没反应 | 坐标陈旧（没重新 dump）/ 点到 stat 标签同名歧义（如 Follow 按钮 vs Following 统计） |
| press_back 掉出 app | messages 列表 back 会退出主 shell → 用 deeplink 重进而不是 back 导航 |
| 重装后白屏/launcher | dev-client 丢 recent bundle → 灌 localhost deeplink，还不行去 launcher UI 点 localhost 行 |
| run-as cat 出 0 字节 | 命令链里 cd 干扰；单独跑；确认包 debuggable |
| DB 查不到最新写入 | 忘拉 -wal 文件 |
| input text 丢字 | MIUI 焦点竞态——tap 聚焦后 sleep 再 text；要可靠去用 mini-agent 的 verified-fill |
