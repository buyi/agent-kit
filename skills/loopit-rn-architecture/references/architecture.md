# Loopit RN Layer Rules

This repo uses a compact FSD-style model: layer controls dependency direction, slice controls business ownership, segment controls file role.

FSD reference points: layers are standardized, slices partition code by business domain, segments group code by technical purpose such as `ui`, `api`, and `model`. FSD also recommends incremental adoption for existing codebases.

## Layers

| Path | Layer | Role |
|---|---|---|
| `app/**` | route | Expo Router shell. Select a feature screen and pass route params. |
| `src/features/<slice>/**` | feature | Business screen, view-model hook, feature UI, use-case service. |
| `src/data/<slice>/**` | data | API calls, DTOs, mappers, persistence/resource adapters. |
| `src/store/**` | store | Client-side state SSOT. UI subscribes; use-case services write. |
| `src/components/common/**` | shared-ui | Business-free reusable UI controls. |
| `src/types/**`, `src/domain/**` | domain | Pure types, enums, pure helpers. No service/API imports. |
| `src/core/**` | core | Technical foundation: config, bridge wrappers, logging, tracking primitives. |
| `modules/**` | native | Native implementation. RN should enter through typed bridge/core APIs. |

## Allowed Direction

```text
app -> features
features -> data
features -> store
features -> components/common
features -> core
features -> domain
data -> core
data -> domain
store -> core
store -> domain
components/common -> core
```

## Hard Violations

- `domain` imports `data`, API services, stores, UI, feature code, or native modules.
- `data` imports `app`, `features`, `store`, or UI components.
- `store` imports `data`, `features`, `app`, or UI components.
- `components/common` imports business features, data APIs, stores, or app routes.
- `app` directly calls APIs, mutates stores, or calls native modules.
- `features/<slice>` imports another feature slice directly instead of using a lower-level contract.
- RN code calls native modules directly instead of a typed `src/core/**` bridge wrapper.

## Standard Feature Shape

```text
src/features/<slice>/
  index.ts
  screen.tsx
  hooks/
  service/
  ui/
  model/
```

Segment meaning:

- `screen`: route-facing feature screen.
- `hooks`: view-model hooks and UI state derivation.
- `service`: use-case orchestration, side effects, store writes.
- `ui`: feature-specific presentational components.
- `model`: feature-local types and pure helpers.

## Standard Data Shape

```text
src/data/<slice>/
  api/
  dto/
  mapper/
```

Segment meaning:

- `api`: remote calls and transport-specific request wrappers.
- `dto`: backend request/response shapes.
- `mapper`: DTO to app/domain shape conversion.

## Data, Store, Shared UI Relationship

These are support layers under `features`, not peers that freely depend on each other.

```text
feature service calls data
feature service writes store
feature screen/hook reads store
shared UI receives props and callbacks only
data never writes store
store never calls data
common UI knows no business slice
```

## Current-Code Rule

Existing legacy code is baseline. For migrations, report violations first, then fix the touched path only. New code should use the target shape.
