# Loopit RN Reserved Slices

Use these slice names for new RN work unless the user explicitly chooses a new business name.

| Slice | Owns |
|---|---|
| `auth` | Login, registration, session, guest identity. |
| `onboarding` | New-user flow, birthday gate, agreements, first-run gates. |
| `create` | Create, edit, draft, remix, game or skill publishing. |
| `feed` | Home feed, discovery feed, exposure, feed item composition. |
| `profile` | User profile, public profile, follow relationship surface. |
| `search` | Search entry, results, suggestions. |
| `interaction` | Like, favorite, comment, mention, browse history. |
| `im` | Conversation, message, private chat entry. |
| `notification` | Notification center, push settings, in-app notices. |
| `referral` | Invite, referral, growth links. |
| `share` | Share sheet, share landing bridge, open graph helpers. |
| `commerce` | Credits, payment, monetization, paid entitlements. |

## Existing Name Mapping

| Existing wording | Slice |
|---|---|
| birthday gate | `onboarding` |
| legal, agreement, consent | `onboarding` |
| draft, drafts | `create` |
| remix | `create` |
| game, skill publishing | `create` |
| profile feed | `feed` for feed rendering; `profile` for profile business. |
| comment, mention, browse history | `interaction` |
| credits | `commerce` |
| splash activity | `feed` unless it is pure platform boot logic. |
| abtest, i18n, debug, config | `core` or repo-native utility location. |

## Route Mapping

| Route path | Slice |
|---|---|
| `app/(auth)/**` | `auth` |
| `app/register/**` | `auth` or `onboarding`; pick by user intent. |
| `app/login-entry/**` | `auth` |
| `app/(tabs)/create.tsx` | `create` |
| `app/create-edit/**` | `create` |
| `app/(tabs)/drafts.tsx` | `create` |
| `app/discover/**` | `feed` |
| `app/feed/**` | `feed` |
| `app/profile/**` | `profile` |
| `app/user/[id]/**` | `profile` |
| `app/search/**` | `search` |
| `app/im/**` | `im` |
| `app/notifications/**` | `notification` |
| `app/invite/**` | `referral` |
| `app/open/invite/**` | `referral` |
| `app/share/**` | `share` |
| `app/credits/**` | `commerce` |
