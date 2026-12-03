#!/usr/bin/env bash
set -euo pipefail

API="${1:?Android API level is required}"
PACKAGE="com.liberivixer.youtubeharvester.debug"
[[ "$API" =~ ^[0-9]+$ ]]

# Retry dependency resolution only; execute the actual device tests once.
for attempt in 1 2 3; do
    if ./gradlew help --no-daemon; then
        break
    fi
    if [ "$attempt" -eq 3 ]; then
        exit 1
    fi
    sleep 5
done

./gradlew installDebug installDebugAndroidTest --no-daemon
if [ "$API" -le 28 ]; then
    adb shell pm grant "$PACKAGE" android.permission.WRITE_EXTERNAL_STORAGE
elif [ "$API" -ge 33 ]; then
    adb shell pm grant "$PACKAGE" android.permission.POST_NOTIFICATIONS
fi
adb shell am force-stop "$PACKAGE"
./gradlew connectedDebugAndroidTest \
    -Pandroid.testInstrumentationRunnerArguments.notAnnotation=com.liberivixer.youtubeharvester.RequiresExternalFixture \
    --no-daemon
