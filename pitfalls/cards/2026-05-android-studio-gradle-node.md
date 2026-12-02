# Android Studio Gradle Cannot Start Node

## Symptom

Android Studio / Gradle sync fails while evaluating Android settings:

```text
A problem occurred evaluating settings 'android'.
> A problem occurred starting process 'command 'node''

Caused by: java.io.IOException: Cannot run program "node"
error=2, No such file or directory
```

`node` may still work from a normal terminal.

## Context

- Machine: macOS
- Project shape: Expo / React Native Android build
- Tool surface: Android Studio Gradle sync
- Date captured: 2026-05-29

## Root Cause

Android Studio is launched as a macOS GUI app and may not inherit the interactive shell `PATH` from zsh, nvm, or Homebrew. React Native / Expo Gradle scripts call `node` during settings evaluation, so the sync fails before normal project configuration can recover.

## Fix

Run:

```bash
/Users/buyi/yongyue/skill/fix-android-studio-node.sh
```

The script resolves Node, writes `NODE_BINARY` and `PATH` into the macOS GUI environment with `launchctl setenv`, then reopens Android Studio.

## Verification

If Gradle still uses an old daemon, stop it once from Android Studio Terminal:

```bash
cd android && ./gradlew --stop
```

Then sync again.

## Prevention

When the user wants no repository changes, prefer this script-first fix. Do not modify app Gradle files unless explicitly asked for a project-level committed fix.

## Keywords

android, android-studio, gradle, node, path, macos, gui-app
