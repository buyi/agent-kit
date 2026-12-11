# Claude → Codex 对照目录

状态：existing=已有对应入口；adapter=文本适配；adapter_dependency=文本适配但需核对服务/CLI；unsupported=未安装兼容入口。

触发方式：manual。安装不代表业务流程已实际验证。

| Claude 入口 | Codex 入口 | 状态 | 范围/依赖 |
| --- | --- | --- | --- |
| `/buyi:arch-review` | `cc-buyi-arch-review` | adapter |  |
| `/buyi:bugfix` | `cc-buyi-bugfix` | adapter |  |
| `/buyi:feature` | `cc-buyi-feature` | adapter |  |
| `/buyi:figma-mcp-restore` | `figma-mcp-restore` | existing |  |
| `/buyi:git-commit` | `cc-buyi-git-commit` | adapter |  |
| `/buyi:icon` | `cc-buyi-icon` | adapter |  |
| `/buyi:ui-refine` | `cc-buyi-ui-refine` | adapter_dependency | Figma MCP/plugin connection |
| `/pitfall` | `cc-pitfall` | adapter |  |
| `/app-store-connect-release` | `app-store-connect-release` | existing |  |
| `/buyi:auto-loop` | `cc-buyi-auto-loop-guide` | adapter |  |
| `/buyi:auto-test` | `cc-buyi-auto-test-guide` | adapter |  |
| `/buyi:build-pack` | `cc-buyi-build-pack-guide` | adapter |  |
| `/buyi:cloud-branch-absorb` | `cc-buyi-cloud-branch-absorb-guide` | adapter |  |
| `/buyi:code-lint` | `cc-buyi-code-lint-guide` | adapter |  |
| `/buyi:figma-icon-strict` | `cc-buyi-figma-icon-strict-guide` | adapter |  |
| `/buyi:getting-started` | `cc-buyi-getting-started-guide` | adapter |  |
| `/buyi:git-commit` | `cc-buyi-git-commit-guide` | adapter |  |
| `/buyi:git-conflict` | `cc-buyi-git-conflict-guide` | adapter |  |
| `/buyi:hello-world` | `cc-buyi-hello-world-guide` | adapter |  |
| `/buyi:im-heal` | `cc-buyi-im-heal-guide` | adapter |  |
| `/buyi:lib-select` | `cc-buyi-lib-select-guide` | adapter |  |
| `/buyi:loopit-refactor-context` | `cc-buyi-loopit-refactor-context-guide` | adapter |  |
| `/buyi:parallel-worktree-dev` | `cc-buyi-parallel-worktree-dev-guide` | adapter |  |
| `/buyi:run-debug` | `cc-buyi-run-debug-guide` | adapter |  |
| `/buyi:ui-refine` | `cc-buyi-ui-refine-guide` | adapter_dependency | Figma MCP/plugin connection |
| `/clone-website` | `clone-website` | existing |  |
| `/eas-ios-internal-install` | `eas-ios-internal-install` | existing |  |
| `/grill-me` | `grill-me` | existing |  |
| `/lark-approval` | `lark-approval` | existing |  |
| `/lark-attendance` | `lark-attendance` | existing |  |
| `/lark-base` | `lark-base` | existing |  |
| `/lark-calendar` | `lark-calendar` | existing |  |
| `/lark-contact` | `lark-contact` | existing |  |
| `/lark-doc` | `lark-doc` | existing |  |
| `/lark-drive` | `lark-drive` | existing |  |
| `/lark-event` | `lark-event` | existing |  |
| `/lark-im` | `lark-im` | existing |  |
| `/lark-mail` | `lark-mail` | existing |  |
| `/lark-minutes` | `lark-minutes` | existing |  |
| `/lark-okr` | `lark-okr` | existing |  |
| `/lark-openapi-explorer` | `lark-openapi-explorer` | existing |  |
| `/lark-shared` | `lark-shared` | existing |  |
| `/lark-sheets` | `lark-sheets` | existing |  |
| `/lark-skill-maker` | `lark-skill-maker` | existing |  |
| `/lark-slides` | `lark-slides` | existing |  |
| `/lark-task` | `lark-task` | existing |  |
| `/lark-vc` | `lark-vc` | existing |  |
| `/lark-whiteboard` | `lark-whiteboard` | existing |  |
| `/lark-wiki` | `lark-wiki` | existing |  |
| `/lark-workflow-meeting-summary` | `lark-workflow-meeting-summary` | existing |  |
| `/lark-workflow-standup-report` | `lark-workflow-standup-report` | existing |  |
| `/loopit-device-harness` | `loopit-device-harness` | existing |  |
| `/loopit-focus-storm-triage` | `cc-loopit-focus-storm-triage` | adapter |  |
| `/loopit-game-triage` | `cc-loopit-game-triage` | adapter |  |
| `/loopit-rn-architecture` | `loopit-rn-architecture` | existing |  |
| `/loopit-runtime-logs` | `loopit-runtime-logs` | existing |  |
| `/loopit-startup-baseline` | `loopit-startup-baseline` | existing |  |
| `/loopit-verify` | `cc-loopit-verify` | adapter |  |
| `/loopit-verify-ios` | `cc-loopit-verify-ios` | adapter |  |
| `/openspec-share` | `openspec-share` | existing |  |
| `/read-pr-intent-first` | `read-pr-intent-first` | existing |  |
| `/seedleap-sentry` | `seedleap-sentry` | existing |  |
| `/seedleap-sentry.claude-backup` | `seedleap-sentry` | existing |  |
| `/sentry-cli` | `sentry-cli` | existing |  |
| `/slocal-db-triage` | `cc-slocal-db-triage` | adapter |  |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:docx` | `documents:documents` | existing |  |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:google-workspace` | `cc-synced-google-workspace` | adapter_dependency | Google Workspace connector or reviewed local CLI |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:import-memory` | `cc-synced-import-memory` | adapter_dependency | compatible memory tool |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:lunch-decider` | `cc-synced-lunch-decider` | adapter |  |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:morning` | `cc-synced-morning` | adapter |  |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:pdf` | `pdf:pdf` | existing |  |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:pptx` | `presentations:Presentations` | existing |  |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:skill-creator` | `skill-creator` | existing |  |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:vps-static-site-deploy` | `cc-synced-vps-static-site-deploy` | adapter |  |
| `/synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:xlsx` | `spreadsheets:Spreadsheets` | existing |  |
| `/tea-local-report` | `tea-local-report` | existing |  |
| `/thinkdata-reporting` | `thinkdata-reporting` | existing |  |
| `/validation-probe` | `validation-probe` | existing |  |
| `/wubage-review-loop` | `wubage-review-loop` | existing |  |
| `/buyi:auto-loop` | `cc-loopit-buyi-auto-loop` | adapter | Loopit； |
| `/buyi:bump-version` | `cc-loopit-buyi-bump-version` | adapter | Loopit； |
| `/buyi:cn-commit` | `cc-loopit-buyi-cn-commit` | adapter | Loopit； |
| `/buyi:maestro-fix` | `cc-loopit-buyi-maestro-fix` | adapter | Loopit； |
| `/buyi:maestro-test` | `cc-loopit-buyi-maestro-test` | adapter | Loopit； |
| `/buyi:maestro-watch` | `cc-loopit-buyi-maestro-watch` | adapter | Loopit； |
| `/buyi:ui-check` | `cc-loopit-buyi-ui-check` | adapter_dependency | Loopit；Chrome browser provider; map its real current API before use |
| `/buyi:verify` | `cc-loopit-buyi-verify` | adapter | Loopit； |
| `/dev-usb` | `cc-loopit-dev-usb` | adapter | Loopit； |
| `/opsx:apply` | `openspec-apply-change` | existing | Loopit； |
| `/opsx:archive` | `openspec-archive-change` | existing | Loopit； |
| `/opsx:explore` | `openspec-explore` | existing | Loopit； |
| `/opsx:propose` | `openspec-propose` | existing | Loopit； |
| `/opsx:sync` | `openspec-sync-specs` | existing | Loopit； |
| `/opsx:update` | `openspec-update-change` | existing | Loopit； |
| `/trellis:continue` | `trellis-continue` | existing | Loopit； |
| `/trellis:finish-work` | `trellis-finish-work` | existing | Loopit； |
| `/grill-me` | `grill-me` | existing | Loopit； |
| `/grilling` | `grill-me` | existing | Loopit； |
| `/loopit-global-motion-rules` | `cc-loopit-global-motion-rules` | adapter | Loopit； |
| `/openspec-apply-change` | `openspec-apply-change` | existing | Loopit； |
| `/openspec-archive-change` | `openspec-archive-change` | existing | Loopit； |
| `/openspec-explore` | `openspec-explore` | existing | Loopit； |
| `/openspec-propose` | `openspec-propose` | existing | Loopit； |
| `/openspec-sync-specs` | `openspec-sync-specs` | existing | Loopit； |
| `/openspec-update-change` | `openspec-update-change` | existing | Loopit； |
| `/stream` | `stream` | existing | Loopit； |
| `/stream-android` | `stream-android` | existing | Loopit； |
| `/stream-builder` | `stream-builder` | existing | Loopit； |
| `/stream-cli` | `stream-cli` | existing | Loopit； |
| `/stream-docs` | `stream-docs` | existing | Loopit； |
| `/stream-flutter` | `stream-flutter` | existing | Loopit； |
| `/stream-react-native` | `stream-react-native` | existing | Loopit； |
| `/stream-swift` | `stream-swift` | existing | Loopit； |
| `/trellis-before-dev` | `trellis-before-dev` | existing | Loopit； |
| `/trellis-brainstorm` | `trellis-brainstorm` | existing | Loopit； |
| `/trellis-break-loop` | `trellis-break-loop` | existing | Loopit； |
| `/trellis-check` | `trellis-check` | existing | Loopit； |
| `/trellis-meta` | `trellis-meta` | existing | Loopit； |
| `/trellis-session-insight` | `trellis-session-insight` | existing | Loopit； |
| `/trellis-spec-bootstrap` | `trellis-spec-bootstrap` | existing | Loopit； |
| `/trellis-update-spec` | `trellis-update-spec` | existing | Loopit； |
| `/ui-design-handoff` | `cc-loopit-ui-design-handoff` | adapter | Loopit； |
| `/ui-ux-reviewer` | `cc-loopit-ui-ux-reviewer` | adapter_dependency | Loopit；Figma MCP/plugin connection |
| `/superpowers:brainstorming` | `cc-superpowers-brainstorming` | adapter |  |
| `/superpowers:dispatching-parallel-agents` | `cc-superpowers-dispatching-parallel-agents` | adapter |  |
| `/superpowers:executing-plans` | `cc-superpowers-executing-plans` | adapter |  |
| `/superpowers:finishing-a-development-branch` | `cc-superpowers-finishing-a-development-branch` | adapter |  |
| `/superpowers:receiving-code-review` | `cc-superpowers-receiving-code-review` | adapter |  |
| `/superpowers:requesting-code-review` | `cc-superpowers-requesting-code-review` | adapter |  |
| `/superpowers:subagent-driven-development` | `cc-superpowers-subagent-driven-development` | adapter |  |
| `/superpowers:systematic-debugging` | `cc-superpowers-systematic-debugging` | adapter |  |
| `/superpowers:test-driven-development` | `cc-superpowers-test-driven-development` | adapter |  |
| `/superpowers:using-git-worktrees` | `cc-superpowers-using-git-worktrees` | adapter |  |
| `/superpowers:using-superpowers` | `cc-superpowers-using-superpowers` | adapter |  |
| `/superpowers:verification-before-completion` | `cc-superpowers-verification-before-completion` | adapter |  |
| `/superpowers:writing-plans` | `cc-superpowers-writing-plans` | adapter |  |
| `/superpowers:writing-skills` | `cc-superpowers-writing-skills` | adapter |  |
| `/superpowers-developing-for-claude-code:developing-claude-code-plugins` | `cc-superpowers-claude-developing-claude-code-plugins` | adapter |  |
| `/superpowers-developing-for-claude-code:working-with-claude-code` | `cc-superpowers-claude-working-with-claude-code` | adapter |  |
| `/superpowers-chrome:browsing` | `cc-superpowers-chrome-browsing` | adapter_dependency | Chrome browser provider; map its real current API before use |
| `/elements-of-style:writing-clearly-and-concisely` | `cc-elements-of-style-writing-clearly-and-concisely` | adapter |  |
| `/episodic-memory:remembering-conversations` | `cc-episodic-memory-remembering-conversations` | adapter_dependency | episodic-memory MCP service；compatible memory tool |
| `/superpowers-lab:finding-duplicate-functions` | `cc-superpowers-lab-finding-duplicate-functions` | adapter |  |
| `/superpowers-lab:mcp-cli` | `cc-superpowers-lab-mcp-cli` | adapter |  |
| `/superpowers-lab:using-tmux-for-interactive-commands` | `cc-superpowers-lab-using-tmux-for-interactive-commands` | adapter |  |
| `/superpowers-lab:windows-vm` | `cc-superpowers-lab-windows-vm` | adapter |  |
| `/connectonion:aaron-build-my-agent` | `cc-connectonion-aaron-build-my-agent` | adapter |  |
| `/connectonion:aaron-review-my-code` | `cc-connectonion-aaron-review-my-code` | adapter |  |
| `/connectonion:design-refine` | `cc-connectonion-design-refine` | adapter |  |
| `/connectonion:generate-code-map-headers` | `cc-connectonion-generate-code-map-headers` | adapter |  |
| `/connectonion:linus-review-my-code` | `cc-connectonion-linus-review-my-code` | adapter |  |
| `/agent-sdk-dev:new-sdk-app` | `cc-agent-sdk-dev-new-sdk-app` | adapter |  |
| `/code-review:code-review` | `cc-code-review-code-review` | adapter |  |
| `/frontend-design:frontend-design` | `cc-frontend-design-frontend-design` | adapter |  |
| `/ralph-wiggum:cancel-ralph` | `—` | unsupported | Claude Code Stop hook；原循环依赖 Claude Stop hook；不在 Codex 中创建或删除 .claude/ralph-loop.local.md。持久任务应另按 Codex Goal 能力设计。 |
| `/ralph-wiggum:help` | `—` | unsupported | Claude Code Stop hook；原循环依赖 Claude Stop hook；不在 Codex 中创建或删除 .claude/ralph-loop.local.md。持久任务应另按 Codex Goal 能力设计。 |
| `/ralph-wiggum:ralph-loop` | `—` | unsupported | Claude Code Stop hook；原循环依赖 Claude Stop hook；不在 Codex 中创建或删除 .claude/ralph-loop.local.md。持久任务应另按 Codex Goal 能力设计。 |
| `/commit-commands:clean_gone` | `cc-git-clean-gone` | adapter |  |
| `/commit-commands:commit-push-pr` | `cc-git-commit-push-pr` | adapter |  |
| `/commit-commands:commit` | `cc-git-commit` | adapter |  |
| `/pr-review-toolkit:review-pr` | `cc-pr-review-toolkit-review-pr` | adapter |  |
| `/everything-claude-code:build-fix` | `cc-ecc-build-fix` | adapter |  |
| `/everything-claude-code:checkpoint` | `cc-ecc-checkpoint` | adapter |  |
| `/everything-claude-code:code-review` | `cc-ecc-code-review` | adapter |  |
| `/everything-claude-code:e2e` | `cc-ecc-e2e` | adapter |  |
| `/everything-claude-code:eval` | `cc-ecc-eval` | adapter |  |
| `/everything-claude-code:learn` | `cc-ecc-learn` | adapter |  |
| `/everything-claude-code:orchestrate` | `cc-ecc-orchestrate` | adapter |  |
| `/everything-claude-code:plan` | `cc-ecc-plan` | adapter |  |
| `/everything-claude-code:refactor-clean` | `cc-ecc-refactor-clean` | adapter |  |
| `/everything-claude-code:setup-pm` | `cc-ecc-setup-pm` | adapter |  |
| `/everything-claude-code:tdd` | `cc-ecc-tdd` | adapter |  |
| `/everything-claude-code:test-coverage` | `cc-ecc-test-coverage` | adapter |  |
| `/everything-claude-code:update-codemaps` | `cc-ecc-update-codemaps` | adapter |  |
| `/everything-claude-code:update-docs` | `cc-ecc-update-docs` | adapter |  |
| `/everything-claude-code:verify` | `cc-ecc-verify` | adapter |  |
| `/everything-claude-code:backend-patterns` | `cc-ecc-backend-patterns` | adapter |  |
| `/everything-claude-code:clickhouse-io` | `cc-ecc-clickhouse-io` | adapter |  |
| `/everything-claude-code:coding-standards` | `cc-ecc-coding-standards` | adapter |  |
| `/everything-claude-code:continuous-learning` | `cc-ecc-continuous-learning` | adapter |  |
| `/everything-claude-code:eval-harness` | `cc-ecc-eval-harness` | adapter |  |
| `/everything-claude-code:frontend-patterns` | `cc-ecc-frontend-patterns` | adapter |  |
| `/everything-claude-code:project-guidelines-example` | `cc-ecc-project-guidelines-example` | adapter |  |
| `/everything-claude-code:security-review` | `cc-ecc-security-review` | adapter |  |
| `/everything-claude-code:strategic-compact` | `cc-ecc-strategic-compact` | adapter |  |
| `/everything-claude-code:tdd-workflow` | `cc-ecc-tdd-workflow` | adapter |  |
| `/everything-claude-code:verification-loop` | `cc-ecc-verification-loop` | adapter |  |
| `/codex:adversarial-review` | `cc-codex-adversarial-review` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:cancel` | `cc-codex-cancel` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:rescue` | `cc-codex-rescue` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:result` | `cc-codex-result` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:review` | `cc-codex-review` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:setup` | `cc-codex-setup` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:status` | `cc-codex-status` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:transfer` | `cc-codex-transfer` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:codex-cli-runtime` | `cc-codex-codex-cli-runtime` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:codex-result-handling` | `cc-codex-codex-result-handling` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/codex:gpt-5-4-prompting` | `cc-codex-gpt-5-4-prompting` | adapter_dependency | original codex-companion CLI scripts; Claude-only gate flags do not port |
| `/figma:figma-code-connect` | `cc-figma-code-connect` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-create-new-file` | `cc-figma-create-new-file` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-design-to-code` | `cc-figma-design-to-code` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-generate-design` | `cc-figma-generate-design` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-generate-diagram` | `cc-figma-generate-diagram` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-generate-library` | `cc-figma-generate-library` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-generative-plugins` | `cc-figma-generative-plugins` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-implement-motion` | `cc-figma-implement-motion` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-shaders` | `cc-figma-shaders` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-swiftui` | `cc-figma-swiftui` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-use` | `cc-figma-use` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-use-figjam` | `cc-figma-use-figjam` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-use-motion` | `cc-figma-use-motion` | adapter_dependency | Figma MCP/plugin connection |
| `/figma:figma-use-slides` | `cc-figma-use-slides` | adapter_dependency | Figma MCP/plugin connection |

## 插件运行时

以下只记录原插件安装情况；未复制 hooks、MCP 配置、LSP、账号或密钥。

- superpowers@superpowers-marketplace: 来源存在；条目 14；hooks=True / MCP=False / LSP=False。
- superpowers-developing-for-claude-code@superpowers-marketplace: 来源存在；条目 2；hooks=False / MCP=False / LSP=False。
- superpowers-chrome@superpowers-marketplace: 来源存在；条目 1；hooks=False / MCP=True / LSP=False。
- elements-of-style@superpowers-marketplace: 来源存在；条目 1；hooks=False / MCP=False / LSP=False。
- episodic-memory@superpowers-marketplace: 来源存在；条目 1；hooks=True / MCP=True / LSP=False。
- superpowers-lab@superpowers-marketplace: 来源存在；条目 4；hooks=False / MCP=False / LSP=False。
- connectonion@connectonion-marketplace: 来源存在；条目 5；hooks=False / MCP=False / LSP=False。
- agent-sdk-dev@claude-code-plugins: 来源存在；条目 1；hooks=False / MCP=False / LSP=False。
- code-review@claude-code-plugins: 来源存在；条目 1；hooks=False / MCP=False / LSP=False。
- frontend-design@claude-code-plugins: 来源存在；条目 1；hooks=False / MCP=False / LSP=False。
- ralph-wiggum@claude-code-plugins: 来源存在；条目 3；hooks=True / MCP=False / LSP=False。
- commit-commands@claude-code-plugins: 来源存在；条目 3；hooks=False / MCP=False / LSP=False。
- pr-review-toolkit@claude-code-plugins: 来源存在；条目 1；hooks=False / MCP=False / LSP=False。
- security-guidance@claude-code-plugins: 来源存在；条目 0；hooks=True / MCP=False / LSP=False。
- swift-lsp@claude-plugins-official: 来源存在；条目 0；hooks=False / MCP=False / LSP=False。
- everything-claude-code@everything-claude-code: 来源存在；条目 26；hooks=True / MCP=False / LSP=False。
- clangd-lsp@claude-plugins-official: 来源存在；条目 0；hooks=False / MCP=False / LSP=False。
- codex@openai-codex: 来源存在；条目 11；hooks=True / MCP=False / LSP=False。
- figma@claude-plugins-official: 来源存在；条目 14；hooks=False / MCP=True / LSP=False。
- buyi-figma@buyi-common-skills: 来源缺失；条目 0；hooks=False / MCP=False / LSP=False。
- warp@claude-code-warp: 来源存在；条目 0；hooks=True / MCP=False / LSP=False。
