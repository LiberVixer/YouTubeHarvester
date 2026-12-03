#!/usr/bin/env bash
set -euo pipefail

API="${1:?Android API level is required}"
[[ "$API" =~ ^[0-9]+$ ]]
python3 -m unittest discover -s ../.github/scripts -p 'test_android_device_results.py' -v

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

started="$(date +%s)"
./gradlew --init-script ../.github/scripts/android_test_install.gradle connectedDebugAndroidTest \
    -Pandroid.testInstrumentationRunnerArguments.notAnnotation=com.liberivixer.youtubeharvester.RequiresExternalFixture \
    --no-daemon
python3 ../.github/scripts/check_android_device_results.py \
    app/build/outputs/androidTest-results/connected/debug "$API" --since "$started"
