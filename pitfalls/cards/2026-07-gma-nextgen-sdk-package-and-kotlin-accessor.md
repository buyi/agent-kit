# GMA Next-Gen SDK 两个反直觉点：复用 gms.ads 包名 + Kotlin 属性/函数无法从 javap 判别

## Symptom

Android 接入 Google Swipeable Interstitial 广告时连续三类编译/判断错误：

1. 照着「经典版 GMA SDK」的字段名写代码，编译报 40+ 条 `Unresolved reference`：
   ```
   FeedSwipeableInterstitialAdManager.kt:463 Unresolved reference 'loadedAdapterResponseInfo'
   FeedSwipeableInterstitialAdManager.kt:464 Unresolved reference 'adSourceId'
   （其余 30+ 条是 "Cannot infer type" 的连锁噪音）
   ```
2. 想用「dex 里有没有 `com.google.android.gms.ads.*`」判断是否混入了经典版 SDK —— 判据无效。
3. `ad.screenHoldDuration` / `MobileAds.isInitialized()` / `ad.isCustomClickGestureEnabled`
   三次写法各错一次，每次都要靠编译器报错才发现。

## Context

- 2026-07-27，`/Users/buyi/yongyue/leap_loopit_rn`，`modules/native-feed/android`
- Android：`com.google.android.libraries.ads.mobile.sdk:ads-mobile-sdk:1.2.1`（GMA **Next-Gen**）
- iOS：`Google-Mobile-Ads-SDK >= 13.5.0` + `GoogleMobileAds_Private`（主线 pod）
- Swipeable Interstitial 在 Android 只存在于 Next-Gen 分发，经典版 `play-services-ads` 没有

## Root Cause

**坑 1 · Next-Gen SDK 把共享类型放在了经典版的包名空间下。**

```bash
unzip -l ads-mobile-sdk-1.2.1/jars/classes.jar | grep -c "com/google/android/gms/ads/"
# 92
```

`AdError` / `AdSize` / `MobileAds` / `RequestConfiguration` / `VideoController` / `MediationUtils`
等 92 个类由 Next-Gen AAR 自己提供，包名却是 `com.google.android.gms.ads`。
所以「grep 到 gms.ads == 用了经典版」是**错的判据**，两代 SDK 包名空间交叠。

这也是字段名写错的诱因：包名一样容易让人以为 API 也一样，实际 Next-Gen 全部改名：

| 经典版 | Next-Gen 1.2.1 |
|---|---|
| `info.loadedAdapterResponseInfo` | `info.loadedAdSourceResponseInfo` |
| `loaded.adSourceId` | `loaded.id` |
| `loaded.adSourceName` | `loaded.name` |
| `loaded.adSourceInstanceId` | `loaded.instanceId` |
| `loaded.adSourceInstanceName` | `loaded.instanceName` |

**坑 2 · javap 的 JVM 签名无法区分 Kotlin 属性和函数。**

SDK 是 Kotlin 写的。javap 看到的都是 `getFoo()`，但 Kotlin 调用方写法不同：

- 声明为 `val foo` → 调用写 `.foo`（合成属性）
- 声明为 `fun getFoo()` → 调用必须写 `.getFoo()`

**Kotlin 合成属性只对 Java 声明的 getter 生效**，对 Kotlin 声明的 `fun getX()` 无效。
实测同一个 SDK 里三种情况都有，且 `is` 前缀也不统一：

| 成员 | 正确写法 |
|---|---|
| `ad.adEventCallback` / `videoLifecycleCallbacks` / `placementId` | 属性，**无括号** |
| `ad.getAdSize()` / `getScreenHoldDuration()` / `getResponseInfo()` | 函数，**带括号** |
| `MobileAds.isInitialized` | **属性**（无括号） |
| `ad.isCustomClickGestureEnabled()` | **函数**（带括号）← 同为 is 前缀，形式相反 |

## Fix

**判别方法：读 class 文件的 Kotlin metadata 名字表，不看 javap 签名。**

```bash
unzip -qo <sdk>.jar 'com/.../SwipeableInterstitialAd.class'
javap -v -p SwipeableInterstitialAd.class \
  | grep -o 'd2=.*' | tr ',' '\n' | grep -oE '"[a-zA-Z][A-Za-z0-9]*"' | sort -u
```

- 名字表里**同时**出现 `"foo"` 和 `"getFoo"` → 是属性，写 `.foo`
- 只出现 `"getFoo"`（无裸名） → 是函数，写 `.getFoo()`

**确认是否混入经典版 SDK：不能靠包名，要靠经典版独有的标志类 + 依赖树。**

```bash
# 1. app 级 runtime classpath（不是模块级 compile classpath）
./gradlew :app:dependencies --configuration prodReleaseRuntimeClasspath | grep -i ads
# 只应有 ads-mobile-sdk + play-services-ads-identifier(GAID) + androidx.privacysandbox.ads

# 2. 产物 dex 逐类比对
strings -a classes*.dex | grep -oE 'Lcom/google/android/gms/ads/[A-Za-z0-9$/]*;' | sort -u
# 与 AAR 提供的 92 个对比，差额应只有 gms/ads/identifier/AdvertisingIdClient*（GAID 库）
# 经典版独有标志：AdRequest / AdView / interstitial/InterstitialAd / dynamite / nonagon / internal
```

## Verification

- `./gradlew :native-feed:compileDebugKotlin` → BUILD SUCCESSFUL
- 反向验证：临时把修复还原成经典版字段名，编译立即复现原报错
- dex 实测：97 个 `gms/ads/*` 引用 = AAR 提供 92 + GAID 库 5，经典版标志类命中数全为 0

## Prevention

1. **接入任何 Kotlin 写的三方 SDK 前，先 dump 一次 metadata 名字表**，别凭 javap 猜属性还是函数。
   三次踩坑说明这不是偶发——同一个 SDK 内部就不统一。
2. **换代 SDK（Next-Gen / v2 / 新分发）时，包名相同 ≠ API 相同。** 逐个字段对着真实签名核，
   不要照搬旧版代码或记忆里的 API 名。
3. **判断依赖洁净度要查 app 级 runtime classpath + 产物 dex**，模块级 compile classpath
   证明不了别的依赖有没有把旧 SDK 带进来。
4. 阳性对照：任何"搜不到 = 不存在"的结论，先用一个必然存在的目标验证搜索方法本身有效
   （本次曾用 `play-services-ads` 的 stub aar 得出错误结论，因为它的 classes.jar 只有 488 字节）。

## Keywords

GMA Next-Gen, ads-mobile-sdk, SwipeableInterstitialAd, com.google.android.gms.ads,
Kotlin metadata, 合成属性, synthetic property, Unresolved reference, javap, d2=,
loadedAdSourceResponseInfo, isCustomClickGestureEnabled, isInitialized, AdMob, 包名复用
