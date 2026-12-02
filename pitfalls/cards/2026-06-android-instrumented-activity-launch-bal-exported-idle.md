# 从 instrumented 测试进程把 exported=false 的 Activity 推到前台：BAL / exported / idle 三道坑

## Symptom

想让一个停泊的 androidTest 进程把库自己的某个 Activity 推到前台（给外部 agent 驱动），三种方式各自失败：

1. 进程内 `ctx.startActivity(intent)`：不报错，但前台仍是桌面（Activity 没起来）。
2. `adb shell am start -n <testpkg>/<activityFQCN>`：`SecurityException: not exported from uid …`。
3. `ActivityScenario.launch` / `Instrumentation.startActivitySync`：45s 后 `Could not launch intent … within 45000 milliseconds. Perhaps the main thread has not gone idle…`。

## Context

- expo 库（`native-im`）的 Activity 在 main manifest 是 `exported=false`；测试进程在后台。
- 目标是把它前台化后**停泊**，由外部 uiautomator 驱动。

## Root Cause

- ① `ctx.startActivity`：Android 12+ 的 **background-activity-launch (BAL) 限制**——后台进程启动 Activity 被静默拦截。
- ② `am start`：shell（uid 2000）启动 **`exported=false`** 的 Activity 被拒。
- ③ `ActivityScenario`/`startActivitySync`：它们**等主线程 idle** 才返回，而实时刷新的页面（IM 会话页有协程 Flow/列表持续刷新）**永不 idle** → 超时。

## Fix

- 解 ②：**androidTest manifest 覆盖 `exported=true`**（仅测试 APK，不碰 main/release）：
  ```xml
  <manifest xmlns:tools="http://schemas.android.com/tools">
    <application>
      <activity android:name="…ui.XxxActivity"
                android:exported="true"
                tools:replace="android:exported" />  <!-- 不是 tools:node="merge" -->
    </application>
  </manifest>
  ```
  注意：覆盖已有属性要 `tools:replace="android:exported"`，用 `tools:node="merge"` 会报 manifest merger 冲突。
- 解 ①③：用外部 **`am start`**（shell 特权，不受 BAL、不等 idle）拉起，配合上面的 exported override。

## Verification

`adb shell am start -n <testpkg>/<activityFQCN>` 成功；`dumpsys activity activities | grep topResumedActivity` 显示该 Activity 在前台；进程持续 alive（停泊）。

## Prevention

instrumented 进程要把"实时刷新页"前台化给外部驱动时，**别用 ActivityScenario/startActivitySync（等 idle）**；走 androidTest manifest `exported=true`(tools:replace) + 外部 `am start`。

## Keywords

Android, BAL, background activity launch, exported=false, am start, SecurityException not exported, ActivityScenario, startActivitySync, main thread idle, tools:replace, androidTest manifest, instrumented, 前台化, 停泊
