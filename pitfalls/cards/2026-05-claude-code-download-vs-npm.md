# Claude Code Downloaded Binary vs npm Global Package

## Symptom

Two `claude` executables can exist on the same machine with different versions:

```text
/Users/buyi/.local/bin/claude --version
2.1.156 (Claude Code)

/opt/homebrew/bin/claude --version
2.1.29 (Claude Code)
```

This makes it unclear which Claude Code instance is being used.

## Context

- Machine: macOS
- Date captured: 2026-05-29
- Preferred CLI: downloaded/native Claude Code build
- Preferred desktop app: normal macOS Claude app

## Root Cause

The machine had two installation channels:

- Downloaded/native build:
  `/Users/buyi/.local/bin/claude -> /Users/buyi/.local/share/claude/versions/<version>`
- npm global package:
  `/opt/homebrew/bin/claude -> /opt/homebrew/lib/node_modules/@anthropic-ai/claude-code/cli.js`

They are the same product family but different installation instances and version managers.

## Fix

Prefer the downloaded/native binary:

```bash
which -a claude
claude --version
```

Expected:

```text
/Users/buyi/.local/bin/claude
2.1.156 (Claude Code)
```

The stale npm version can be removed separately:

```bash
/opt/homebrew/bin/npm uninstall -g @anthropic-ai/claude-code
```

## Verification

After cleanup:

```bash
which -a claude
claude --version
```

`claude` should resolve to `/Users/buyi/.local/bin/claude` and report the latest downloaded/native version.

## Prevention

- CLI should use `/Users/buyi/.local/bin/claude`.
- Desktop usage should use `/Applications/Claude.app`.
- Do not recommend npm-based Claude Code management unless the user explicitly asks about npm installation.

## Keywords

claude-code, version-management, npm, downloaded-binary, path, macos
