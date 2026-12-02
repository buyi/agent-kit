---
name: "app-store-connect-release"
description: "Use when preparing or operating App Store Connect iOS releases, TestFlight builds, public links, QR install flows, localized release notes, or semi-automated App Store submission work."
---

# App Store Connect Release

Use this skill for iOS release and TestFlight work in App Store Connect.

## Operating Modes

- Use `Chrome` for authenticated App Store Connect pages because Apple login, cookies, trusted devices, and 2FA belong in the user's browser session.
- Use scripts in this skill for deterministic local prep such as locale mapping and release-note normalization.
- Use App Store Connect API or fastlane only when credentials are already configured locally through environment variables, keychain, or CI secrets.

Never ask the user to paste Apple ID passwords, 2FA codes, private keys, API key contents, or session cookies into chat. Never store credentials in skill files.

## Safety Gate

Read-only checks can proceed without extra approval: inspect version status, build status, TestFlight status, tester groups, public-link availability, metadata completeness, screenshots, and release-note text.

Before any state-changing action, stop and ask for explicit confirmation with a concise summary of the exact target app, platform, version, build, locale changes, and action. This includes:

- submit for App Review or Beta App Review
- release a version, start phased release, pause/resume release, or change release timing
- add, remove, expire, or replace builds
- enable or disable a TestFlight public link
- change pricing, availability, age rating, privacy, encryption/export compliance, or app category
- change external tester groups or invite testers at scale

## Standard Workflow

1. Identify the target from the user request: App Store Connect URL, app ID, app name, platform, version, build number, and desired action.
2. If localized "What's New" text is provided, normalize it with `scripts/normalize_release_notes.py`. Use `references/release-notes.md` when the user asks to reuse the short bug-fix template.
3. Inspect current App Store Connect state in Chrome or through configured API/fastlane. Record blockers such as missing compliance answers, missing screenshots, build processing, beta review required, or unavailable public link.
4. Prepare fields but do not perform gated actions until the user confirms.
5. After completion, report exactly what changed and what remains pending.

## Release Notes

Normalize pasted multilingual notes:

```bash
python3 /Users/buyi/yongyue/skill/shared-skills/app-store-connect-release/scripts/normalize_release_notes.py --format markdown < notes.md
```

For machine-readable output:

```bash
python3 /Users/buyi/yongyue/skill/shared-skills/app-store-connect-release/scripts/normalize_release_notes.py --format json < notes.md
```

Default locale mapping used by this skill:

| Label | App Store Connect locale |
|---|---|
| English / 英语 | `en-US` |
| Spanish / 西班牙语 | `es-ES` |
| Japanese / 日语 | `ja` |
| German / 德语 | `de-DE` |
| French / 法语 | `fr-FR` |
| Portuguese (Brazil) / 葡萄牙语（巴西） | `pt-BR` |
| Korean / 韩语 | `ko` |

Preserve user-provided wording unless the user asks for copyediting or translation. If wording looks awkward, flag it as a review note rather than silently rewriting it.

## QR Install Choice

When the user asks for iOS QR-code installation, choose the distribution path before acting:

- Public or long-term users: App Store link QR code.
- Public but unsearchable distribution: Unlisted App link QR code after App Review.
- Beta users without UDID collection: TestFlight public link QR code after Beta App Review.
- Small known-device internal test: Ad Hoc with registered UDIDs.
- Organization-only distribution: Custom App or compliant Enterprise/MDM distribution.

Do not recommend public IPA OTA distribution through enterprise certificates or "super signature" unless the user explicitly asks for risk analysis; explain the compliance and stability risks.

## Output

When reporting back, include:

- target app, version, build, and platform
- locales prepared or changed
- current App Store/TestFlight status
- blockers and required user decisions
- any gated action waiting for confirmation
