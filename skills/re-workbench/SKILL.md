---
name: re-workbench
description: Unified reverse-engineering workflow combining Zword (fast ELF/PE/Mach-O/Wasm/DEX indexing & typed C decompilation) and REA (Ghidra/JADX/Apktool/artifact graphs/evidence ledger/JS & Electron analysis) across local installs and Dockerized meta-rea hosts (macOS, Windows, Linux). Use when analyzing APKs, native .so/.dylib/.dll binaries, Electron/ASAR apps, or orchestrating Zword + REA together.
---

# RE Workbench (`Zword + REA`)

Use this workflow whenever analyzing shipped binaries, Android APKs, native `.so` libraries, or packaged apps with **Zword** and **REA** — whether running natively on a single machine or against a shared/Dockerized `meta-rea` container.

## 1. Establish Runtime Topology & Path Mapping First

Before invoking any file-taking tool, check whether your active `rea` / `zword` MCP server is **local host** or **Dockerized `meta-rea`**:

1. **Dockerized `meta-rea` (local Docker Desktop or remote shared gateway)**
   - Samples live on the host under `meta-rea/data/samples/`, mounted **read-only** inside the container at **`/data/samples`**.
   - Reports and exported artifacts go to **`/data/reports`** (mounted from `meta-rea/data/reports/`).
   - Zword persistent cache lives at **`/data/zword/store`** (never pass store paths as analysis inputs).
   - **Rule:** ALWAYS pass container paths (`/data/samples/<file>`) to `zword` and `rea` MCP tools — never Windows (`C:\...`) or macOS (`/Users/...`) host paths.
2. **Native host install (e.g., local macOS with `~/zword/samples`)**
   - Pass the host absolute path permitted by `--import-root` (for Zword) or the local artifact path (for REA).

If a tool rejects a path as outside `--import-root`, tell the user to copy/drop the sample into `meta-rea/data/samples/` (or the configured sample directory) instead of attempting to bypass the sandbox boundary.

## 2. Engine Routing: When to Use Zword vs REA

Use the right engine first instead of duplicating heavy work across both:

| Task | Primary Engine | Why |
| :--- | :--- | :--- |
| Fast `.so` / ELF / PE / Mach-O / Wasm / DEX triage, symbol/string search, xrefs, C pseudocode | **Zword** | Rust native speed, persistent content-addressed store cache across sessions/users, paginated byte-backed outputs |
| Android APK Java/Kotlin classes, method bodies, cross-class references | **REA** (`inspect_android_package` → `search_android_classes` → `inspect_android_class` / `inspect_android_method` → `trace_android_references`) | Full JADX headless MCP integration with evidence IDs |
| Android Manifest & XML resource decoding | **REA** (`decode_android_resources`) | Backed by pinned Apktool 3.0.3 |
| Archive/package inventory (APK/IPA/DMG/ZIP/ASAR), Electron/JS bundles, Mach-O/plist/signatures | **REA** (`open_binary`, `inspect_artifact`, `analyze_javascript_application`) | Structured container graph & JS/Electron boundaries |
| Deep native cross-check, type/struct recovery, call paths, batch decompile, Evidence Bundle export | **REA** (Ghidra 12.1.4 provider) | Full Ghidra headless analysis to double-check complex obfuscated functions found via Zword |
| Linux-x64 offline ELF layout/mitigations or crash core analysis (when enabled) | **REA** (`inspect_binary_layout`, `inspect_recorded_crash`) | Available on `linux/amd64` containers built with `INSTALL_LINUX_X64_EXTRAS=1` |

## 3. Standard 5-Step APK + Native `.so` Investigation Pipeline

Follow this order to produce complete, evidence-backed reports without burning tokens blindly:

1. **Identity, Signatures & Size Ledger**
   - Record SHA-256, package name, versionName/versionCode, min/targetSdk, signing certificate/scheme, channel block (e.g. Walle), and ZIP size breakdown by subsystem (DEX / resources / native `.so` / offline bundles / ML models / media).
2. **Manifest & Entrypoints (REA Apktool / JADX)**
   - Inspect `AndroidManifest.xml`: `Application` subclass, launcher/exported Activities, Services, Receivers, Providers, URL Schemes, permissions, and `networkSecurityConfig`.
3. **Java/Kotlin Mechanism Trace (REA JADX)**
   - Trace initialization, dynamic DEX/plugin loaders, remote config/routing hooks, upgrade pipelines, network/crypto wrappers, and `System.loadLibrary` / `native` method declarations.
4. **Native `.so` Deep Dive (Zword First → REA Ghidra Cross-Check)**
   - Extract or open target `.so` under `/data/samples/`.
   - Use **Zword** to map exports, imports, `JNI_OnLoad`, `RegisterNatives` tables, key strings, xrefs, and clean C pseudocode.
   - Use **REA (Ghidra)** when you need second-opinion decompilation, data-type inspection, or cross-function call graphs on obfuscated routines.
5. **Dynamic Verification Boundary (Host Only)**
   - Static Docker analysis ends at static evidence. Do **not** try to pass USB devices into macOS/Windows Docker Desktop.
   - When real-device traffic or runtime verification is needed, hand off to host-side skills:
     - Repackaging (`debuggable=true` + MITM trust): `android-apk-debug-mitm-repack`
     - Live logcat + decrypted HTTPS capture: `android-8083-panel-observability`

## 4. Evidence & Safety Redlines

- **Never fabricate or over-claim:** Explicitly label static-only reports as static analysis (no runtime execution / no live traffic capture).
- **Anchor every major claim:** Cite exact class/method names, file offsets, `.so` symbol/virtual addresses, or REA Evidence IDs.
- **Keep samples read-only:** Never mutate original binaries under `/data/samples`; write derived extractions or Markdown/HTML reports only to `/data/reports` or a dedicated working directory.
- **Never execute untrusted target binaries** on the host or inside the workbench container.
