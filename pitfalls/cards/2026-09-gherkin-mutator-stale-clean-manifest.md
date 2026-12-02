# Uncle Bob gherkin-mutator（Go 版）：脏运行不会清掉上次的干净 manifest，下次差分直接跳过 → 门假绿

## 症状
`gherkin-mutator --level full` 报 `survived=1`、退出 1；紧接着不改任何东西再跑默认 `--level hard`，报 `total=0 ... skipped_scenarios=1`、退出 0。spec 明明没连到 app，验收变异门却绿了。

## 环境
- github.com/unclebob/Acceptance-Pipeline-Specification @ accaa33（2026-09-10），`go build ./cmd/...` 的 Go 后备二进制（本机无 Babashka）
- 项目 /Users/buyi/buyisure/hello-ss（Kotlin/Gradle），runner 为 `guards/acceptance/kotlin/runner_worker.py`

## 根因
`internal/mutation/manifest.go`：`WriteMutationMetadata` 只把本次「干净」的 scenario 写进 `current.Scenarios`，然后 `mergeReusablePreviousScenarios` 把上一次 manifest 里 hash 仍匹配的条目原样合并回来，且 `cmd` 里调用时 level 写死为 `"hard"`（manifest.go:78），与本次 `--level full` 无关。于是同一 scenario 本次有存活，仍带着上次的 `Survived: 0` 留在 feature 文件顶部的 manifest 注释块里。

## 修复（本地防线，不改上游）
`guards/acceptance/acceptance-gate.sh`：mutate 失败时剥掉 feature 文件里的 `# acceptance-mutation-manifest-begin/end` 块与 `# mutation-stamp:` 行，强制下次全量重跑。

## 验证
`guards/acceptance/selftest.sh` 第 4 步：桩 runner 全存活 → 断言 feature 里没有 manifest → 换全杀 runner 跑 hard 级别 → 断言 `total=3 killed=3`（没跳过）。hello-ss 真项目同样复现并通过。

## 预防
- 任何带「差分 / 缓存上次结果」的裁判，上线前必须测「脏运行之后再跑」这一步，不只测「干净后跳过」。
- 差分工具的 manifest 别手改；失败后要么工具清、要么门清。

## 关键词
gherkin-mutator, acceptance mutation, differential, manifest, skipped_scenarios, false green, unclebob, APS
