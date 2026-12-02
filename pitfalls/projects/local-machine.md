# Local Machine Pitfalls

## Claude Code

- CLI should use downloaded/native build: `/Users/buyi/.local/bin/claude`.
- Desktop should use `/Applications/Claude.app`.
- See [Claude Code downloaded binary vs npm global package](../cards/2026-05-claude-code-download-vs-npm.md).
- See [Claude Code version management](../playbooks/claude-code-version-management.md).

## Android Studio

- Android Studio may not inherit shell `PATH`.
- Use `/Users/buyi/yongyue/skill/fix-android-studio-node.sh` when Gradle cannot find `node`.
- See [Android Studio Gradle cannot start node](../cards/2026-05-android-studio-gradle-node.md).
