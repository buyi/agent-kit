# 升级不生效三连查：PATH 影子 → wrapper 平台包 → 常驻守护进程

## Symptom

`npm i -g @openai/codex@latest` 显示成功（changed 2 packages），`codex --version` 依旧 0.142.1；换 nvm 的 npm 再装还是旧版；软链修好 CLI 后，插件调用仍报「model requires a newer version of Codex」。

## Context

- 2026-07-13，跑 Codex adversarial review 需要 `gpt-5.6-sol`（要求新版 CLI）。
- 机器同时存在 `~/.hermes/node`（npm 实际 prefix）与 `~/.nvm/versions/node/v24.13.0`（占 PATH）两套全局。

## Root Cause

三层各自独立地让升级不生效：
1. **PATH 影子**：npm 装到 hermes prefix，PATH 命中的是 nvm 里的旧 codex。
2. **wrapper 委托平台包**：`codex.js` 只是启动器，真身在 `@openai/codex-darwin-arm64/vendor/.../bin/codex`；主包升了、嵌套平台包没升，版本仍旧。
3. **常驻守护进程**：插件 broker 持有旧二进制起的 `codex app-server` 长驻进程，CLI 升级后仍复用旧进程。

## Fix

```bash
which codex && codex --version          # 1. PATH 命中的是谁
npm root -g                             # 2. npm 实际装到哪（对比 which）
ln -sf <实际新版入口> <PATH 命中的路径>   #    或统一 prefix
pgrep -fl 'app-server|<tool>'           # 3. 杀旧守护进程（注意区分用户交互会话——看 TTY）
```

## Verification

杀 broker 后新 app-server 从 hermes 树（0.144.3）拉起，review 正常执行。

## Prevention

- 任何「升级后行为没变」先跑三连查，顺序固定：PATH → 委托真身 → 常驻进程。
- 杀进程前 `ps -o tty` 区分守护进程（`??`）与用户交互会话（`ttysNNN`），后者不动。

## Keywords

npm global prefix, nvm hermes 双前缀, codex app-server, wrapper vendor binary, upgrade not effective
