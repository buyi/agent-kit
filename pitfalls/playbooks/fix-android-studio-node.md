# Fix Android Studio Node Environment

## When To Use

Use when Android Studio or Gradle sync reports it cannot start `node`, especially with:

```text
Cannot run program "node"
error=2, No such file or directory
```

## Procedure

Run:

```bash
/Users/buyi/yongyue/skill/fix-android-studio-node.sh
```

If using a non-standard app name:

```bash
ANDROID_STUDIO_APP="Android Studio Preview" /Users/buyi/yongyue/skill/fix-android-studio-node.sh
```

If Gradle still fails after Android Studio reopens:

```bash
cd android && ./gradlew --stop
```

Then sync again.

## Notes

This is a local machine environment fix, not a repository fix.
