# Loopit SmartCachedImage / cfImage 的「看起来生效、其实没生效」三连陷阱

## Symptom

- 给 `<SmartCachedImage transform={{width:N}}>` 加 transform 想降解码内存，真机 `[imgchk]` 却显示 `transformed:false, transformReason:"already_transformed"`，内存一点没降。
- 文档/注释宣称「缓存键忽略 query 提升命中」，但 grep `cacheKey` 发现它只进了日志，没喂给图片加载层。
- `Image.prefetch(url)` 预取的封面在目标页打不中缓存（publish 封面、闪屏冷启动）。

## Context

- 仓库：`leap_loopit_rn`（Expo + RN + expo-image）。
- 组件：`src/components/common/SmartCachedImage.tsx`、`src/utils/cfImage.ts`、数据 mapper（`src/data/services/feedItemMapper.ts`、`src/modules/discover/services/PlayableService.ts` / `ChartService.ts`、`ProfileFeedFlowService.ts`）。
- 发现于 2026-05-29 真机回归 `feature/image_avatar_unify` 分支时。

## Root Cause

三个独立机制，都让「显示侧的图片配置」悄悄失效：

1. **transform 分层重复（幂等 no-op）**：cover / author 头像的 URL 在 **mapper 层就已 `cfImage(..., {width: 档位})` 预转换**（`feedItemMapper` 用 FEED_COVER_WIDTH / FEED_AVATAR_WIDTH=40，`PlayableService` 用 PLAYABLE_GRID_COVER_WIDTH）。`cfImage` 看到 URL 里已有 `/cdn-cgi/image/` 就返回 `already_transformed` 跳过。所以显示侧再传 `transform` 完全无效（runtime 实测 DiscoverGridCard.cover 16/16 already_transformed）。**档位的单一真值在 mapper 层，不在显示侧。**

2. **cacheKey 是死代码**：`generateCacheKey(finalUri)`（去 query）算出来后**只用于 `[imgchk]` 日志与错误上报 extra**，从没赋给 expo `Image.source.cacheKey`（`imageSource = { uri: finalUri }` 而已）。真实缓存键是 **expo-image 默认 = 完整 finalUri**。「忽略 query 提命中」从未生效。

3. **prefetch 按完整 URL 建键**：expo `Image.prefetch(urls, options)` 的 `ImagePrefetchOptions` 只有 `cachePolicy`/`headers`，**不接受 cacheKey**；预取永远按完整 URL 建键。所以若哪天把机制 2 的自定义 cacheKey 真接上加载层，反而会和 prefetch 失配、预取全打不中。当前「不接 cacheKey」是有意保护 prefetch 命中。

## Fix

- **别在显示侧给 mapper 已处理的字段加 transform**：cover/avatar 用 mapper 预转换的 URL，显示侧 `<SmartCachedImage>` / `<Avatar>` 不要再传 `transform`（Avatar 内部 transform 同理对已转换 URL 幂等跳过，无害但冗余）。要改档位就改 mapper。
- **prefetch 想命中渲染缓存**：两边用同一个 URL（同 `cfImage(..., 同档位)` 产物），且**不要给该图设自定义 cacheKey**，让 expo 两边都按完整 URL 建键。这些 CDN 图不带 query（CloudFront 签名走 Cookie header），所以完整 URL 即稳定键。
- 文档别再写「缓存键忽略 query 提命中」；写明「缓存键=expo 默认完整 URL，generateCacheKey 仅日志用」。

## Verification

- 真机 `[imgchk]` 看 `transformed` + `transformReason`：mapper 已转的应是 `already_transformed`。
- grep `cacheKey` 确认有没有进 `imageSource` / `<Image cacheKey=>`（当前没有 = 死代码）。
- 预取命中：目标页加载该图时 `[imgchk]` 的 `hit:true` / `ms` 极小。

## Prevention

- 改图片尺寸/档位前，先确认这条字段是不是 mapper 已 `cfImage` 过 —— 是就改 mapper，别在 callsite 叠加。
- 「降内存/提命中」类改动必须真机 `[imgchk]` 实测 `transformed`/`kb`/`hit` 验证，别凭代码读就下结论（本轮就有过 commit 声称降内存实为幂等 no-op，后被 revert）。
- CI 盲区提醒：`scripts/check-image-component-usage.js` 的 import 规则拦不住渲染层 `<Image source={{uri}}>` 直出远程图，已新增 `direct-image-uri` 规则（回溯标签判定）冻结清单；新增直出会被拦。

## Keywords

loopit, expo-image, cfImage, SmartCachedImage, cacheKey, transform, already_transformed, prefetch, mapper, image-cache, 幂等, 档位
