# Evidence contract

`gamewave-evidence/1` stores `projectId`, `versionId`, title, entry/cover URL and discovery profile/page/UTC. API receipts retain method/body, HTTP status and business code; identity/auth fields and nested JSON strings are sanitized.

`source.files[]` contains URL, status, byte count, content type, raw-byte SHA-256 and content-addressed gzip path. The hash is for decoded original bytes, not the gzip container. `source.failures`, `truncated` and `completeDeclaredSourceGraph` are independent of whether the game rendered successfully. Optional missing manifest does not invalidate an inline game; missing declared script does.

`engine` records primary and other detected render engines, source offset/excerpt and confidence. `overview` quotes API description with basis. `gameplay` keeps the description-backed draft and separately labelled mechanic signals; semantic review stays pending until someone reviews concrete source or actual play. Never create unobserved scoring, winning or multiplayer rules.

`provenance.confirmedImports` is reserved for direct public import records. `signals` is weaker evidence. `productionChannel` distinguishes external-import metadata from unconfirmed creation. Preserve `runtime_spec.model` as metadata, not inferred authorship. LocalStorage, stub leaderboard and no-op cloud saves are material behavior and belong in curated review.

`runtime.status=not-device-executed` is the default. To attach runtime evidence, match project+version+source/build identity and provide actual device case/trace/report with action and evidence times. A source crawl's HTTP log is not a runtime game API capture.

Counters:

- Discovered: distinct project IDs in the catalog.
- Source collected: entry and declared/discovered graph archived, within stated bounds.
- Structural quality: source hashes valid, graph complete, engine classified and overview available.
- Semantic reviewed: gameplay reviewed from named source artifacts or actual play; independent of structural quality.
- Confirmed origin: direct import evidence; unknown is allowed but remains unknown.
- Device executed: actual trace-backed samples only.

The dashboard is read-only, bound to loopback; it exposes sanitized API receipts and source text, never a public unauthenticated endpoint. A hosted report must be separately sanitized and preserve the requested audience.
