#!/bin/bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PACKAGE="yt-harvester"
VERSION="${1:-1.2.2}"
ARCH="all"
FOXICMP_DIR="${YTD_FOXICMP_DIR:-}"
MEDIA_TOOLS_DIR="${YTD_MEDIA_TOOLS_DIR:-}"
if [ -n "$FOXICMP_DIR" ]; then
    test -x "$FOXICMP_DIR/foxicmp-qt"
    ARCH="$(dpkg --print-architecture)"
    test "$ARCH" = amd64
fi
if [ -n "$MEDIA_TOOLS_DIR" ]; then
    ARCH="$(dpkg --print-architecture)"
    test "$ARCH" = amd64
fi
PLAYER_DEPENDS=""
if [ -n "$FOXICMP_DIR" ]; then
    PLAYER_DEPENDS=", libmpv2, libqt6core6t64 (>= 6.4), libqt6dbus6t64, libqt6gui6t64, libqt6network6t64, libqt6opengl6t64, libqt6openglwidgets6t64, libqt6widgets6t64, libavformat60, libavcodec60, libavutil58, liblcms2-2, libx11-6, libxi6, qt6-qpa-plugins"
fi
BUILD_DIR="$ROOT_DIR/dist/deb-build"
PKG_DIR="$BUILD_DIR/${PACKAGE}_${VERSION}_${ARCH}"
APP_DIR="$PKG_DIR/opt/yt-harvester"
BIN_DIR="$PKG_DIR/usr/bin"
DESKTOP_DIR="$PKG_DIR/usr/share/applications"
ICON_DIR="$PKG_DIR/usr/share/icons/hicolor/256x256/apps"
DOC_DIR="$PKG_DIR/usr/share/doc/$PACKAGE"

rm -rf "$PKG_DIR"
mkdir -p "$APP_DIR/assets" "$APP_DIR/scripts" "$BIN_DIR" "$DESKTOP_DIR" "$ICON_DIR" "$DOC_DIR" "$PKG_DIR/DEBIAN"

install -m 0755 "$ROOT_DIR/tray_launcher.py" "$APP_DIR/tray_launcher.py"
install -m 0644 "$ROOT_DIR/yth_common.py" "$APP_DIR/yth_common.py"
install -m 0644 "$ROOT_DIR/yth_queue.py" "$APP_DIR/yth_queue.py"
install -m 0644 "$ROOT_DIR/yth_updater.py" "$APP_DIR/yth_updater.py"
install -m 0644 "$ROOT_DIR/yth_app_updater.py" "$APP_DIR/yth_app_updater.py"
install -m 0644 "$ROOT_DIR/i18n_locales.py" "$APP_DIR/i18n_locales.py"
install -m 0755 "$ROOT_DIR/run_download.sh" "$APP_DIR/run_download.sh"
install -m 0755 "$ROOT_DIR/start_tray.sh" "$APP_DIR/start_tray.sh"
install -m 0644 "$ROOT_DIR/requirements.txt" "$APP_DIR/requirements.txt"
install -m 0644 "$ROOT_DIR/requirements-linux-lock.txt" "$APP_DIR/requirements-linux-lock.txt"
mkdir -p "$APP_DIR/tools/linux"
YTDLP_SHA256="$(sed -n 's/^sha256=//p' "$ROOT_DIR/android/runtime.properties")"
printf '%s  %s\n' "$YTDLP_SHA256" "$ROOT_DIR/android/app/src/main/res/raw/ytdlp" | sha256sum --check --status
install -m 0644 "$ROOT_DIR/android/app/src/main/res/raw/ytdlp" "$APP_DIR/tools/linux/yt-dlp"
install -m 0755 "$ROOT_DIR/scripts/fetch_desktop_tools.py" "$APP_DIR/scripts/fetch_desktop_tools.py"
install -m 0755 "$ROOT_DIR/scripts/downloader.py" "$APP_DIR/scripts/downloader.py"
install -m 0644 "$ROOT_DIR/scripts/progressive_download.py" "$APP_DIR/scripts/progressive_download.py"
install -m 0644 "$ROOT_DIR/scripts/progressive_session.py" "$APP_DIR/scripts/progressive_session.py"
install -m 0644 "$ROOT_DIR/scripts/progressive_hls.py" "$APP_DIR/scripts/progressive_hls.py"
install -m 0644 "$ROOT_DIR/scripts/progressive_pipe.py" "$APP_DIR/scripts/progressive_pipe.py"
install -m 0644 "$ROOT_DIR/scripts/foxicmp_windows.py" "$APP_DIR/scripts/foxicmp_windows.py"
install -m 0644 "$ROOT_DIR/scripts/foxicmp_preview.py" "$APP_DIR/scripts/foxicmp_preview.py"
install -m 0644 "$ROOT_DIR/scripts/foxicmp_profiles.py" "$APP_DIR/scripts/foxicmp_profiles.py"
install -m 0644 "$ROOT_DIR/scripts/foxicmp_remux.py" "$APP_DIR/scripts/foxicmp_remux.py"
mkdir -p "$APP_DIR/scripts/foxicmp"
install -m 0644 "$ROOT_DIR"/scripts/foxicmp/*.py "$ROOT_DIR/scripts/foxicmp/LICENSE.txt" "$ROOT_DIR/scripts/foxicmp/UPSTREAM.json" "$ROOT_DIR/scripts/foxicmp/README.md" "$APP_DIR/scripts/foxicmp/"
install -m 0755 "$ROOT_DIR/scripts/mark_channel_archived.py" "$APP_DIR/scripts/mark_channel_archived.py"
install -m 0755 "$ROOT_DIR/scripts/migrate_archive_details.py" "$APP_DIR/scripts/migrate_archive_details.py"
install -m 0755 "$ROOT_DIR/scripts/check_channel_sections.py" "$APP_DIR/scripts/check_channel_sections.py"
install -m 0644 "$ROOT_DIR/assets/YTH-logo.png" "$APP_DIR/assets/YTH-logo.png"
install -m 0644 "$ROOT_DIR/assets/yt-harvester.png" "$APP_DIR/assets/yt-harvester.png"
install -m 0644 "$ROOT_DIR/assets/overview-logo.png" "$APP_DIR/assets/overview-logo.png"
install -m 0644 "$ROOT_DIR/assets/video-placeholder.png" "$APP_DIR/assets/video-placeholder.png"
install -m 0644 "$ROOT_DIR/assets/queue-scheduler.png" "$APP_DIR/assets/queue-scheduler.png"
install -m 0644 "$ROOT_DIR/assets/ui.dat" "$APP_DIR/assets/ui.dat"
install -m 0644 "$ROOT_DIR/assets/YTH-logo.png" "$ICON_DIR/yt-harvester.png"
if [ -n "$FOXICMP_DIR" ]; then
    mkdir -p "$APP_DIR/FoxicMP"
    for name in foxicmp-qt foxicmp-demux-worker foxicmp-remux-stream-worker foxicmp-shader-check continuous-remux-worker.json; do
        install -m 0644 "$FOXICMP_DIR/$name" "$APP_DIR/FoxicMP/$name"
    done
    cp -a "$FOXICMP_DIR/translations" "$APP_DIR/FoxicMP/"
    license="$FOXICMP_DIR/LICENSE.txt"
    if [ ! -f "$license" ]; then license="$FOXICMP_DIR/../LICENSE.txt"; fi
    install -m 0644 "$license" "$APP_DIR/FoxicMP/LICENSE.txt"
    install -m 0644 "$ROOT_DIR/packaging/foxicmp-lock.json" "$APP_DIR/FoxicMP/harvester-player-lock.json"
fi
if [ -n "$MEDIA_TOOLS_DIR" ]; then
    mkdir -p "$APP_DIR/tools/linux/ffmpeg" "$APP_DIR/tools/linux/deno"
    install -m 0755 "$MEDIA_TOOLS_DIR/ffmpeg/ffmpeg" "$MEDIA_TOOLS_DIR/ffmpeg/ffprobe" "$APP_DIR/tools/linux/ffmpeg/"
    install -m 0644 "$MEDIA_TOOLS_DIR/ffmpeg/LICENSE.txt" "$APP_DIR/tools/linux/ffmpeg/"
    install -m 0755 "$MEDIA_TOOLS_DIR/deno/deno" "$APP_DIR/tools/linux/deno/"
fi

cat > "$BIN_DIR/yt-harvester" <<'EOF'
#!/bin/sh
APP_DIR="/opt/yt-harvester"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/yt-harvester"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/yt-harvester"
CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/yt-harvester"

mkdir -p "$DATA_DIR" "$CONFIG_DIR" "$CACHE_DIR" "$DATA_DIR/temp"
touch "$DATA_DIR/channels.txt" "$DATA_DIR/queue.txt" "$DATA_DIR/yt_archive.txt" "$DATA_DIR/archive_details.jsonl"

if [ ! -f "$CONFIG_DIR/.env" ]; then
    cat > "$CONFIG_DIR/.env" <<'ENVEOF'
# Telegram settings for YouTube Harvester.
# Fill these values before running downloads:
# BOT_TOKEN=your-telegram-bot-token
# CHANNEL_ID=your-telegram-channel-id
#
# Optional:
# PROXY_URL=127.0.0.1:9050
ENVEOF
    chmod 0600 "$CONFIG_DIR/.env" 2>/dev/null || true
fi

export YTD_APP_DIR="$APP_DIR"
export YTD_DATA_DIR="$DATA_DIR"
export YTD_CONFIG_DIR="$CONFIG_DIR"
export YTD_CACHE_DIR="$CACHE_DIR"
export YTD_ENV_FILE="$CONFIG_DIR/.env"
export YTD_SETTINGS_FILE="$CONFIG_DIR/settings.json"
export YTD_SCHEDULES_FILE="$CONFIG_DIR/schedules.json"
export YTD_CHANNEL_RULES_FILE="$CONFIG_DIR/channel_rules.json"
export YTD_QUICK_REQUEST_FILE="$CONFIG_DIR/requests/quick_download.request"
export YTD_SHOW_MAIN_REQUEST_FILE="$CONFIG_DIR/requests/show_main.request"
export YTD_COMPLETION_EVENT_DIR="$CONFIG_DIR/completion-events"
export YTD_TEMP_DIR="${YTD_TEMP_DIR:-$HOME/temp/YTH}"
export YTD_FINAL_DIR="${YTD_FINAL_DIR:-$HOME/Downloads/YouTubeHarvester}"
export PATH="$HOME/.npm-global/bin:$HOME/.local/bin:$HOME/.deno/bin:$PATH"

exec "$APP_DIR/start_tray.sh" "$@"
EOF
chmod 0755 "$BIN_DIR/yt-harvester"

cat > "$DESKTOP_DIR/yt-harvester.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=YouTube Harvester
Name[ru]=YouTube Harvester
Name[uk]=YouTube Harvester
Name[fr]=YouTube Harvester
Name[es]=YouTube Harvester
Name[hi]=YouTube Harvester
Name[zh]=YouTube Harvester
Name[ar]=YouTube Harvester
Name[ja]=YouTube Harvester
Name[be]=YouTube Harvester
GenericName=Video downloader
GenericName[ru]=Загрузчик видео
GenericName[uk]=Завантажувач відео
GenericName[fr]=Téléchargeur de vidéos
GenericName[es]=Descargador de vídeos
GenericName[hi]=वीडियो डाउनलोडर
GenericName[zh]=视频下载器
GenericName[ar]=أداة تنزيل الفيديو
GenericName[ja]=動画ダウンローダー
GenericName[be]=Загрузнік відэа
Comment=Video downloader with tray interface
Comment[ru]=Загрузчик видео с интерфейсом в трее
Comment[uk]=Завантажувач відео з інтерфейсом у системному треї
Comment[fr]=Téléchargeur de vidéos avec interface de zone de notification
Comment[es]=Descargador de vídeos con interfaz de bandeja del sistema
Comment[hi]=सिस्टम ट्रे इंटरफ़ेस के साथ वीडियो डाउनलोडर
Comment[zh]=带系统托盘界面的视频下载器
Comment[ar]=أداة تنزيل الفيديو بواجهة علبة النظام
Comment[ja]=システムトレイ対応の動画ダウンローダー
Comment[be]=Загрузнік відэа з інтэрфейсам у сістэмным трэі
Exec=yt-harvester
Icon=yt-harvester
Terminal=false
Categories=Network;
StartupNotify=false
StartupWMClass=YouTubeHarvester
EOF

cat > "$PKG_DIR/DEBIAN/control" <<EOF
Package: $PACKAGE
Version: $VERSION
Section: net
Priority: optional
Architecture: $ARCH
Depends: python3 (>= 3.10), python3-pyqt5, python3-pynput, python3-dbus, yt-dlp, ffmpeg, curl$PLAYER_DEPENDS
Recommends: wl-clipboard
Suggests: deno
Maintainer: YouTube Harvester <noreply@users.noreply.github.com>
Description: Video downloader with tray interface
 YouTube Harvester watches configured YouTube and Rutube channels, processes a manual
 YouTube, Rutube, and VK queue through yt-dlp, and can send Telegram notices.
EOF

cat > "$PKG_DIR/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q >/dev/null 2>&1 || true
fi
exit 0
EOF
chmod 0755 "$PKG_DIR/DEBIAN/postinst"

cat > "$PKG_DIR/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q >/dev/null 2>&1 || true
fi
exit 0
EOF
chmod 0755 "$PKG_DIR/DEBIAN/postrm"

cat > "$DOC_DIR/README.Debian" <<'EOF'
YouTube Harvester stores user data outside /opt:

- data:   ~/.local/share/yt-harvester
- config: ~/.config/yt-harvester/.env
- cache:  ~/.cache/yt-harvester

Telegram is optional. To enable it, fill BOT_TOKEN and CHANNEL_ID in
~/.config/yt-harvester/.env or use the application's settings.
EOF
gzip -9n < "$DOC_DIR/README.Debian" > "$DOC_DIR/README.Debian.gz"
rm -f "$DOC_DIR/README.Debian"

find "$PKG_DIR" -type d -exec chmod 0755 {} +
find "$PKG_DIR" -type f -exec chmod 0644 {} +
chmod 0755 "$BIN_DIR/yt-harvester"
chmod 0755 "$APP_DIR/tray_launcher.py" "$APP_DIR/run_download.sh" "$APP_DIR/start_tray.sh" "$APP_DIR/scripts/downloader.py" "$APP_DIR/scripts/mark_channel_archived.py" "$APP_DIR/scripts/migrate_archive_details.py" "$APP_DIR/scripts/check_channel_sections.py"
chmod 0755 "$APP_DIR/scripts/fetch_desktop_tools.py"
chmod 0755 "$PKG_DIR/DEBIAN/postinst" "$PKG_DIR/DEBIAN/postrm"
if [ -n "$FOXICMP_DIR" ]; then
    chmod 0755 "$APP_DIR"/FoxicMP/foxicmp-*
fi
if [ -n "$MEDIA_TOOLS_DIR" ]; then
    chmod 0755 "$APP_DIR"/tools/linux/ffmpeg/* "$APP_DIR"/tools/linux/deno/*
fi

dpkg-deb --root-owner-group --build "$PKG_DIR" "$ROOT_DIR/dist/${PACKAGE}_${VERSION}_${ARCH}.deb"
