# Claude Code Version Management

## Preference

- CLI: use downloaded/native Claude Code at `/Users/buyi/.local/bin/claude`.
- Desktop: use macOS Claude app at `/Applications/Claude.app`.
- Avoid npm global Claude Code unless explicitly needed for diagnosis.

## Check Active CLI

```bash
which -a claude
claude --version
```

Expected preferred entry:

```text
/Users/buyi/.local/bin/claude
```

## Update Downloaded Version

```bash
claude update
```

or:

```bash
claude install latest
```

## Remove Old npm Global Version

Only if it exists and is not needed:

```bash
/opt/homebrew/bin/npm uninstall -g @anthropic-ai/claude-code
```

## Shell Cache

After changing `PATH` or uninstalling an old CLI:

```bash
hash -r
```

This only refreshes the current shell command path cache.
