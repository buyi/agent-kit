# JDK spawn helper 被 SIGKILL：Gradle daemon 起不来 /「starting process 'command node'」假象

- **日期**: 2026-07-27
- **机器**: buyi macBook (arm64, macOS 25.0.0)
- **场景**: leap_loopit_rn `./gradlew :native-feed:testDebugUnitTest`，同一会话早间一直正常，晚间突然连续失败

## 症状（有迷惑性，分三层递进）

1. 第一层（最误导）：`A problem occurred starting process 'command 'node''` —— 看起来像 node/PATH 问题，实际 `which node` 正常
2. 第二层：`./gradlew --stop` 后变成 `A problem occurred starting process 'Gradle build daemon'`，`--status` 显示 0 个 daemon 存活
3. 第三层（真根因，`--stacktrace` 才可见）：
   ```
   Caused by: java.io.IOException: Cannot run program ".../jdk-20.jdk/.../bin/java"
     error=0, Failed to exec spawn helper: pid: 87100, signal: 9
   ```

## 根因

JDK 20 的 `jspawnhelper` 被 macOS **SIGKILL（signal 9）**。典型诱因：JDK 在有 JVM 运行期间被原地更新/替换（Oracle 自动更新等），新旧二进制签名不匹配，macOS 杀掉 fork 出来的 helper。此时**任何**需要 fork 子进程的 Java 操作全挂（gradle client fork daemon、daemon fork node/aapt 都命中），但 `java -version`、`./gradlew --version` 这类不 fork 的操作**看起来完全正常**。

## 修复

切到另一个未被动过的 JDK 即可（无需重启机器验证过）：

```bash
export JAVA_HOME=/Library/Java/JavaVirtualMachines/jdk-17.jdk/Contents/Home
./gradlew ...   # 立即恢复
```

长期：项目 `gradle.properties` 里有现成注释行 `# org.gradle.java.home=/Library/Java/JavaVirtualMachines/jdk-17.jdk/Contents/Home`，取消注释可固定。彻底修 JDK 20 需重装该 JDK（或重启后重试）。

## 验证

- 切 JDK 17 后同一命令 26 tests 正常执行（此前 XML 一直是旧文件——**注意 gradle 失败时 test-results XML 不更新，看时间戳防旧结果误判**）
- `ls -l build/test-results/.../*.xml` 时间戳比对是识别「假绿」的关键一步

## 预防 / 排查顺序

1. gradle 报「starting process」类错误 → 先 `--stacktrace` 找 `Caused by`，别信第一层报错里的进程名
2. 看到 `Failed to exec spawn helper ... signal: 9` → 直接换 JDK，别浪费时间查 node/PATH/内存
3. 读测试结果 XML 前先核时间戳，确认是本次运行产物

## 关键词

gradle daemon, spawn helper, signal 9, SIGKILL, jspawnhelper, Cannot run program java, starting process command node, JDK 更新, JAVA_HOME, macOS

## 追加（同晚同根因扩散）

homebrew python 3.13 的 `pyexpat.cpython-313-darwin.so` 同样报
`code signature not valid ... library load denied by system policy` → `xml.etree` 不可用。
同一病根：本机当晚有 brew/系统更新动过二进制，运行中进程/缓存签名失配。
python 侧 workaround：换 grep/sed 解析，或重开进程/重装 `brew reinstall python@3.13`。
