# Merge 冲突:同一链路双侧平行演进(非超集)→ 语义并集合并,不选边

日期:2026-08-14
仓库:`/Users/buyi/yongyue/leap_loopit_rn`
场景:`dev`(PR #893 个人页/模板页分享闭环) merge 进 `feature/im_for_user_both`,6 文件冲突

## 症状

- `git merge dev` 后 6 个文件 UU。表面是文本冲突,实质是**两侧对同一条链路(IM 文本消息里链接的识别与跳转)各自造了一套能力,且覆盖面互不包含**:
  - ours:站内 `game/tag` 分享链接可点直达,站外一律纯文本不开 WebView(RN `resolveLoopitInternalUrl` + Android `ShareLinkFallback` + iOS `buildFallbackAttributedText`)
  - dev:`user-share/template-share` 链接经注入 resolver 直达,未命中全落 `/im/webview`(RN `pushIMLink`+`resolveAppNativeIMLinkHref` + 双端 `TrustedMessageLinkParser`)
- 测试文件里出现**同输入反向断言**:`https://example.com/article` ours 断言不跳转、dev 断言开 webview——文本上无法"都保留"。

## 三个 auto-merge 静默坑(无冲突标记但结果是坏的)

1. **签名漂移**:dev 把 `navigateFromNativeIMEvent` 改成 async 并给 base 用例补了 `await`;ours 新增的用例是同步调用。auto-merge 各取一边 → ours 用例拿到 Promise,`expect(promise).toBe(true)` 必挂,但没有任何冲突标记提示。
2. **依赖被对侧删除**:dev 删了 base 里的 `jest.mock("externalEntryUrl")`(它不再用);ours 新增用例依赖 `mockBuildFromUrl`。删除区域 ours 未触碰 → auto-merge 静默接受删除 → 合并后文件引用未定义标识符。**教训:对侧删掉的东西,要按"我这侧还有没有消费者"来裁,不是按 git 无冲突就认。**
3. **生成文件手改无意义**:`docs/image-consumers.md`、`modules/native-im/harness/arch-snapshot.json` 是生成物(文件头有 AUTO-GENERATED),冲突直接跑生成器重生:
   ```bash
   node modules/native-im/harness/arch-snapshot.js --write
   npm run image-consumers:write
   ```

## 解法(可复用步骤)

1. `git log --oneline BASE..MERGE_HEAD` / `BASE..HEAD` 先弄清**双方各自的意图**(dev 侧全部来自一个 PR,读它的 commit message 拿到设计口径),再动文本。
2. 判定两套实现是不是超集关系。**不是超集 → 做并集链**:
   - RN:`resolveLinkHref`(page-share)命中→业务路由;未命中→回落站内 game/tag 解析;仍未命中→纯文本;resolver 抛异常→webview 兜底。
   - Kotlin:`content?.let(TrustedMessageLinkParser::resolveDisplaySegments) ?: content?.text?.let(ShareLinkFallback::deriveFallbackSegments)`(注意前者内部已含 `segments ?:`,elvis 链无双重求值)。
   - Swift:`segments ?? IMTrustedMessageLinkParser.segments(in:)`,guard 失败进 `buildFallbackAttributedText`。
3. 反向断言只能拍板一个口径:取**本分支代码注释里明写的最新产品决策**(站外纯文本,更保守),把 dev 那条矛盾测试**改写成验证新并集链**(resolver null→回落站内解析),而不是删掉了事;主动丢弃记录进交付说明。
4. 测试并集时逐条补 `await`/`async`、恢复被删的 mock + `beforeEach` 重置。
5. 验证组合:目标 jest suite 全绿(双方用例都在) + eslint 触达文件 + `npm run lint:im-arch` + `git diff --check` + 全仓 grep 无 `^<<<<<<<`;native 侧 gradle/XCTest 没跑要明确列未验证。

## 交付形态(用户点名要的三件套,效果好)

① 冲突点清单(文件×冲突本质,一行一个) ② 解决策略(并集规则 + 唯一主动丢弃及理由) ③ review 清单(改动文件逐条 + **需拍板项单列**——本例是"站外链接口径"与"page-share 接口失败后的体验",不替用户做产品决定)。不 stage,`git add` 留给用户。

## 关联

- 仓内合同:`docs/skills/conflict_resolution.md`(base/ours/theirs 三路语义对账流程,本卡是它的一次实战 + 补充静默坑)
- 卡片:[2026-06 merge-only iOS 黑屏 overlay avoidance 泄漏](2026-06-loopit-merge-only-ios-blackscreen-overlay-avoidance-leak.md)(同为 merge 引入的语义级问题)

关键词:merge conflict, 平行演进, semantic union, 并集, auto-merge 静默坑, async 签名漂移, jest mock 被删, 反向断言, 生成文件冲突, arch-snapshot, image-consumers, nativeIMNavigate, TrustedMessageLinkParser, ShareLinkFallback
