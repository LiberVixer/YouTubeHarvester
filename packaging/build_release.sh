#!/bin/bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEB_VERSION="${1:-1.2.2}"
RELEASE_VERSION="${2:-1.2.2}"
RELEASE_DIR="${3:-$ROOT_DIR/dist/release}"
mkdir -p "$RELEASE_DIR"
RELEASE_DIR="$(cd "$RELEASE_DIR" && pwd)"
SOURCE_TAR="$RELEASE_DIR/YouTubeHarvester_${RELEASE_VERSION}_source.tar.gz"
DEB_SOURCE="$ROOT_DIR/dist/yt-harvester_${DEB_VERSION}_all.deb"
DEB_TARGET="$RELEASE_DIR/YouTubeHarvester_${RELEASE_VERSION}_linux_all.deb"

YTD_FOXICMP_DIR="" YTD_MEDIA_TOOLS_DIR="" "$ROOT_DIR/packaging/build_deb.sh" "$DEB_VERSION"
cp "$DEB_SOURCE" "$DEB_TARGET"
if [ -n "${YTD_FOXICMP_DIR:-}" ]; then
    "$ROOT_DIR/packaging/build_deb.sh" "$DEB_VERSION"
    cp "$ROOT_DIR/dist/yt-harvester_${DEB_VERSION}_amd64.deb" "$RELEASE_DIR/YouTubeHarvester_${RELEASE_VERSION}_linux_amd64.deb"
fi

SOURCE_ROOT="YouTubeHarvester-${RELEASE_VERSION}"
if git -C "$ROOT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    SOURCE_LIST="$(mktemp)"
    trap 'rm -f "$SOURCE_LIST"' EXIT
    git -C "$ROOT_DIR" ls-files -z > "$SOURCE_LIST"
    if [ -f "$ROOT_DIR/yth_common.py" ] && ! grep -z -q -x -F -- "yth_common.py" "$SOURCE_LIST"; then
        printf 'yth_common.py\0' >> "$SOURCE_LIST"
    fi
    if [ -f "$ROOT_DIR/yth_updater.py" ] && ! grep -z -q -x -F -- "yth_updater.py" "$SOURCE_LIST"; then
        printf 'yth_updater.py\0' >> "$SOURCE_LIST"
    fi
    if [ -f "$ROOT_DIR/yth_app_updater.py" ] && ! grep -z -q -x -F -- "yth_app_updater.py" "$SOURCE_LIST"; then
        printf 'yth_app_updater.py\0' >> "$SOURCE_LIST"
    fi
    if [ -f "$ROOT_DIR/i18n_locales.py" ] && ! grep -z -q -x -F -- "i18n_locales.py" "$SOURCE_LIST"; then
        printf 'i18n_locales.py\0' >> "$SOURCE_LIST"
    fi
    for required_file in \
        scripts/progressive_download.py \
        scripts/progressive_session.py \
        scripts/progressive_hls.py \
        scripts/progressive_pipe.py \
        scripts/foxicmp_preview.py \
        scripts/foxicmp_profiles.py \
        scripts/foxicmp_remux.py \
        scripts/foxicmp_windows.py \
        scripts/foxicmp/__init__.py \
        scripts/foxicmp/progressive_client.py \
        scripts/foxicmp/progressive_windows.py \
        scripts/foxicmp/progressive_integrity.py \
        scripts/foxicmp/progressive_schema.py \
        scripts/foxicmp/progressive_v2.py \
        scripts/foxicmp/LICENSE.txt \
        scripts/foxicmp/UPSTREAM.json \
        scripts/foxicmp/README.md \
        tests/test_foxicmp_preview.py \
        tests/test_foxicmp_profiles.py \
        tests/test_foxicmp_profiles_http.py \
        tests/test_foxicmp_profiles_player.py \
        tests/test_foxicmp_remux.py \
        tests/run_foxicmp_real_profiles.py \
        tests/run_foxicmp_offline_acceptance.py \
        tests/run_foxicmp_windows_qa.ps1 \
        tests/test_foxicmp_windows.py \
        tests/test_foxicmp_player.py \
        tests/run_foxicmp_youtube_acceptance.py \
        tests/foxicmp_long_srt_test.cpp \
        tests/test_progressive_gui.py \
        tests/test_progressive_offline.py \
        docs/foxicmp-linux-integration-20261121.md \
        docs/foxicmp-profiles-20261122.md \
        docs/foxicmp-windows-integration-20261122.md \
        yth_queue.py \
        tests/test_queue_batch.py \
        tests/test_queue_batch_ui.py \
        tests/test_overview_statistics.py \
        tests/test_overview_statistics_gui.py \
        tests/test_network_wait.py \
        tests/test_telegram_preview.py \
        tests/test_last_run_report.py \
        requirements-build.txt \
        requirements-linux-lock.txt \
        requirements-windows-lock.txt \
        scripts/fetch_desktop_tools.py \
        tests/test_desktop_tools.py \
        tests/test_release_versions.py \
        packaging/windows/version_info.txt \
        docs/component-update-20261003.md \
        docs/version-1.2.1-20261003.md \
        .github/dependabot.yml \
        "docs/releases/${RELEASE_VERSION}.md" \
        tests/test_channel_sources.py \
        tests/test_channel_sources_ui.py \
        tests/test_media_sources.py \
        tests/test_preview_download.py; do
        if [ -f "$ROOT_DIR/$required_file" ] && ! grep -z -q -x -F -- "$required_file" "$SOURCE_LIST"; then
            printf '%s\0' "$required_file" >> "$SOURCE_LIST"
        fi
    done
    tar --null \
        --transform "s#^#${SOURCE_ROOT}/#" \
        -czf "$SOURCE_TAR" \
        -C "$ROOT_DIR" \
        -T "$SOURCE_LIST"
else
    tar \
        --exclude-vcs \
        --exclude='./.env' \
        --exclude='./.agents' \
        --exclude='./.codex' \
        --exclude='./.sentry-native' \
        --exclude='./.vscode' \
        --exclude='./.venv' \
        --exclude='./.ruff_cache' \
        --exclude='./android' \
        --exclude='./docs/android-ui-reference' \
        --exclude='./__pycache__' \
        --exclude='./scripts/__pycache__' \
        --exclude='./dist' \
        --exclude='./backups' \
        --exclude='./ffmpeg' \
        --exclude='./deno' \
        --exclude='./tools/windows/ffmpeg' \
        --exclude='./tools/windows/deno' \
        --exclude='./tools/linux' \
        --exclude='./wheelhouse' \
        --exclude='./channel_rules.json' \
        --exclude='./channels.txt' \
        --exclude='./queue.txt' \
        --exclude='./yt_archive.txt' \
        --exclude='./archive_details.jsonl' \
        --exclude='./status.json' \
        --exclude='./last_download_at.txt' \
        --exclude='./stop_requested' \
        --exclude='./download.log' \
        --exclude='./download_*.log' \
        --exclude='./run_download-v*.sh' \
        --exclude='./run_download.sh-old' \
        --exclude='./tray_launcher (*)*.py' \
        --transform "s#^\\.#${SOURCE_ROOT}#" \
        -czf "$SOURCE_TAR" \
        -C "$ROOT_DIR" .
fi

(
    cd "$RELEASE_DIR"
    sha256sum "YouTubeHarvester_${RELEASE_VERSION}_linux_all.deb" \
              "YouTubeHarvester_${RELEASE_VERSION}_source.tar.gz" > "SHA256SUMS-linux.txt"
    if [ -n "${YTD_FOXICMP_DIR:-}" ]; then
        sha256sum "YouTubeHarvester_${RELEASE_VERSION}_linux_amd64.deb" >> "SHA256SUMS-linux.txt"
    fi
)

echo "Release files:"
echo "  $DEB_TARGET"
echo "  $SOURCE_TAR"
echo "  $RELEASE_DIR/SHA256SUMS-linux.txt"
