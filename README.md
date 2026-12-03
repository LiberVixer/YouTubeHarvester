# YouTube Harvester 1.2.2

> Release candidate 1.2.2: release files are still drafts. The Android 8–9 Downloads permission fix passed emulator checks (36 tests on API 26; 38 on API 35); corrected APKs await signing again. Published stable version: [1.2.1](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/v1.2.1).

<p align="center">
  <img src="assets/yt-harvester.png" alt="YouTube Harvester logo" width="128">
</p>

<p align="center">
  <a href="README.md">🇺🇸 🇬🇧 English</a> ·
  <a href="README.ru.md">🇷🇺 Русский</a> ·
  <a href="README.uk.md">🇺🇦 Українська</a> ·
  <a href="README.be.md">🇧🇾 Беларуская</a> ·
  <a href="README.fr.md">🇫🇷 Français</a> ·
  <a href="README.es.md">🇪🇸 Español</a> ·
  <a href="README.hi.md">🇮🇳 हिन्दी</a> ·
  <a href="README.zh.md">🇨🇳 中文</a> ·
  <a href="README.ja.md">🇯🇵 日本語</a> ·
  <a href="README.ar.md">🇸🇦 العربية</a>
</p>

A multilingual downloader for **Linux, Windows, and Android**. Monitor YouTube and Rutube channels, download individual YouTube/Rutube/VK videos, manage a queue and archive, schedule checks, and optionally deliver files or notifications to Telegram.

## Version 1.2.2

2026-12-03. Release **1.2.2**. Desktop preview uses **FoxicMP 0.2.3**: Qt on Linux, Classic on Windows. The source now includes playback during downloads, metadata-first preparation, reopening the player, batch queue entry, live statistics and network-recovery handling. Personal settings and existing screenshots are preserved.

Android: `versionCode 120200`; internal `-debug` builds are not public release APKs.
TalkBack and device-specific accessibility behavior have not been retested for 1.2.2.
Linux Qt bundle: `YouTubeHarvester_1.2.2_linux_amd64.deb` (Mint 22 / Ubuntu 24.04 x64).
Generic Linux: `YouTubeHarvester_1.2.2_linux_all.deb` (external player/tools).
Windows x64: setup EXE, MSI and portable ZIP. Android: four ABI APKs.

[1.2.2 status and components](docs/releases/1.2.2.md) · [Release 1.2.2](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/v1.2.2).

## Desktop Features

- Live overview with channel progress, current media type, download stage,
  speed, ETA, size, recent events, session totals, and daily totals.
- Channel cards with original cached channel artwork and independent switches
  for Videos, Shorts, and live streams.
- Optional paid-content scan with three states: unknown, members-only content
  found, or no members-only content found during the check.
- Manual URL field on the Overview tab with immediate download and queue
  actions.
- Video queue with title, channel, thumbnail preview, duplicate/archive checks,
  retry support, and a second queue pass after all channels are scanned.
- Quick Download window with clipboard URL detection, metadata preview,
  resolution selection, multiple audio and subtitle tracks, immediate download,
  queue action, and a persistent Telegram checkbox.
- Configurable global quick-download hotkey. The default is
  `Ctrl+Shift+Alt+Y`.
- Optional clipboard watcher that opens Quick Download when a supported
  YouTube, Rutube, or VK URL appears.
- Scheduler for automatic runs at selected hours.
- Download archive with type, channel, title, date, source link, local file,
  quality/track variants, containing folder, and record deletion.
- Log viewer with All, Important, and Errors filters.
- Verified application updates from official GitHub Releases for installed,
  portable, and Linux package builds.
- Built-in safe `yt-dlp` check and updater, plus a diagnostics report for the OS, display
  session, tray, hotkey, tools, paths, cache, write access, and free disk space.
- Dark, light, and system themes.
- Startup modes: system tray only, taskbar only, or tray and taskbar together.
- Safe stop, guarded temporary-file cleanup, Windows-safe filenames, and UTF-8
  handling for Windows logs and archive data.
- English by default, with Russian, Ukrainian, Belarusian, French, Spanish,
  Hindi, Chinese, Japanese, and Arabic interfaces.

## Sources and Processing

- **YouTube channels:** Videos, Shorts, and streams, with separate switches and per-section limits. Supported channel forms include handles and channel/user/custom URLs.
- **Rutube channels:** `/channel/ID/` and `/u/name/`, including Videos/Shorts links. Aliases are resolved to avoid duplicates; names and artwork are cached.
- **Rutube shows:** `/metainfo/tv/ID/`, with the show's own title/poster and Videos only. The latest N items are selected from newest to oldest.
- **Individual videos:** YouTube, Rutube, and VK/VK Video links in the manual field, queue, and quick-download workflow. VK channel monitoring and arbitrary Rutube playlists are not supported.

Rutube stream scanning and paid-content probing are disabled. Paid-content detection is YouTube-specific: it reports availability, does not bypass access restrictions, and does not guarantee that inaccessible media can be downloaded. Channel menus can mark recent items as already handled without downloading them.

A harvest processes the manual queue, then enabled channel sections with sequential downloads, then checks the queue again. Archived/duplicate discoveries are skipped. The Channels check validates sections; a harvest starts from Overview or the scheduler. Archive variants retain quality and track choices.

Stopping a desktop download no longer blocks the next run. Protected temporary-file cleanup and retry handling remain enabled; do not manually delete temporary files while a download is active. If a provider, VPN, or proxy fails, check the connection and logs before treating it as an application failure. Region/account restrictions and source-protocol limits still apply.

Desktop downloads pause on DNS failures, unreachable networks, connection resets
and timeouts. Harvester retries the same channel section or queued video after
5, 10, 20, then 30 seconds (continuing every 30 seconds until it succeeds or you
stop). Retries use the original download command, including its proxy/cookies,
not an unrelated ping check. The overview displays "Waiting for network";
outages do not increment the media-error count or advance the channel counter.
Queue links and partial files are retained. HTTP access errors (403/404/429),
private/deleted videos and postprocessing failures keep their normal handling.
An interrupted or failed check never claims that no new videos were found.

## Android

Native Kotlin/Jetpack Compose application for **Android 8.0+ (API 26)**. Four ABI builds: `arm64-v8a`, `armeabi-v7a`, `x86_64`, `x86`.

- Overview, Channels, Queue, Archive, and Settings, plus a download-folder action; ten interface languages, dark/light/system themes, and Arabic RTL.
- The same supported source categories, including Rutube channels and shows; section limits, recent-item marking, scheduled harvests, metadata and thumbnail previews.
- Immediate URL download; the Overview Quick button reads a supported clipboard link only on an explicit tap. Share opens media options. The launcher shortcut opens Overview; optional clipboard monitoring is limited to the foreground app.
- Resolution and multiple audio/subtitle choices, persistent jobs, pause/resume/cancel/retry, progress notifications, and foreground-service downloads. Resume retains the same job and partial files; byte-level continuation depends on the source.
- WorkManager-owned harvest recovery, queue/check reports and daily totals, reboot recovery, MediaStore/SAF storage, archive file access, logs and diagnostics. After Android force-stop, reopen the app; OEM battery restrictions can affect background work.
- Optional Telegram with Android Keystore-protected credentials. Password-protected `.ythbackup` export/import transfers records/settings, **not videos or temporary files**. Import requires an empty destination database; moved files need verified folder relinking.
- APK updates verify SHA-256, package, higher version code and installed certificate before opening the Android installer. Android's bundled `yt-dlp` is updated **with the app**, not by downloading a replacement engine separately.

**VK on Android:** individual VK/VK Video downloads are supported; a public VK download was verified on LDPlayer on 2026-09-14. VK channel monitoring is not implemented. Private or restricted videos may be unavailable.

[Android developer guide](android/README.md) · [Data transfer instructions](android/DATA-TRANSFER.ru.md).

## Android Release Status

Four 1.2.2 APKs use the existing release signing identity. The [1.2.2 source delta](android/legal/SOURCE-REVIEW-1.2.2.md) binds their exact hashes: unchanged native/JVM inputs retain the prior substantive source review; updated yt-dlp preferred sources are included and checked. Fresh physical-device/LDPlayer acceptance is not claimed.

Do **not uninstall an existing tester app** to switch certificates. Encrypted migration has been tested in an isolated QA package, but this does not replace acceptance of the final public candidate.

[Release readiness](android/RELEASE-READINESS.ru.md).

## Screenshots

| Overview | Channels |
| --- | --- |
| ![Overview](docs/screenshots/en/overview.png) | ![Channels](docs/screenshots/en/channels.png) |

| Queue and scheduler | Settings and logs |
| --- | --- |
| ![Queue](docs/screenshots/en/queue.png) | ![Settings](docs/screenshots/en/settings.png) |

### Android

Android 1.2.1, dark theme. Demonstration data.

| Overview | Channels |
| --- | --- |
| <img src="docs/screenshots/android/en/overview.png" alt="Overview Android" width="260"> | <img src="docs/screenshots/android/en/channels.png" alt="Channels Android" width="260"> |

| Queue | Archive |
| --- | --- |
| <img src="docs/screenshots/android/en/queue.png" alt="Queue Android" width="260"> | <img src="docs/screenshots/android/en/archive.png" alt="Archive Android" width="260"> |

**Settings**

<img src="docs/screenshots/android/en/settings.png" alt="Settings Android" width="260">

[Screenshot catalog and capture provenance](docs/screenshots/README.md).

## Downloads

Download all variants from [1.2.2](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/v1.2.2). Complete runtime sources are in the [Android release](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/android-v1.2.2).

| Platform | Files |
| --- | --- |
| Linux | `YouTubeHarvester_1.2.2_linux_amd64.deb`, `YouTubeHarvester_1.2.2_linux_all.deb`, `YouTubeHarvester_1.2.2_source.tar.gz`, `SHA256SUMS-linux.txt` |
| Windows x64 | `YouTubeHarvester_1.2.2_windows_setup.exe`, `YouTubeHarvester_1.2.2_windows_x64.msi`, `YouTubeHarvester_1.2.2_windows_portable.zip`, `SHA256SUMS-windows.txt` |

Public APKs: `YouTubeHarvester-1.2.2-<ABI>-release.apk` for `arm64-v8a`, `armeabi-v7a`, `x86`, `x86_64`. Sources, original notices, BUILD-INFO, SOURCE-REVIEW and SHA256SUMS accompany the release. Local tester APKs are not substitutes.

## Install on Linux

```bash
sudo apt install ./YouTubeHarvester_1.2.2_linux_all.deb
```

Start it from the application menu or run:

```bash
yt-harvester
```

The `.deb` package uses standard per-user locations:

- data: `~/.local/share/yt-harvester`
- settings: `~/.config/yt-harvester`
- cache: `~/.cache/yt-harvester`
- Telegram configuration: `~/.config/yt-harvester/.env`
- default temporary directory: `~/temp/YTH`
- default download directory: `~/Downloads/YouTubeHarvester`

The `.deb` uses distribution Python/Qt/yt-dlp/FFmpeg/curl packages and does not silently upgrade them. Its actual component versions can therefore differ from the pinned development and Windows builds. Deno is suggested, not bundled; supply a compatible JavaScript runtime for full YouTube support.

## Install on Windows

Use the x64 Setup EXE or MSI, or extract the portable ZIP and launch `YouTubeHarvester.exe`. Python, yt-dlp, FFmpeg/FFprobe, and Deno are bundled; no separate installation is required. Defaults: data/cache under `%LOCALAPPDATA%\YouTubeHarvester`, settings under `%APPDATA%\YouTubeHarvester`, temporary files under `%TEMP%\YTH`. Autostart uses the current user's registry key `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.

## Android Installation and Updates

For authorized testers, choose the APK matching the device ABI and update with the same signing certificate, without uninstalling or clearing app data. Allow the Android installer only for the trusted installation source; grant notifications and select the destination folder when needed. Downloads default to `Download/YTH`, or a folder selected through SAF. A differently signed public APK cannot overwrite the current tester installation.

## Run from Source

Linux source runs use `.venv` when present; `YTD_PYTHON` selects another interpreter. The locked desktop environments were verified with Python 3.12. FFmpeg/FFprobe and a JavaScript runtime are external tools on Linux; prepared Deno/FFmpeg tools can be fetched with the checksum-verifying helper below.

Fetch the tools only when absent: the helper refuses existing target directories. Keep your existing `.env`; enter real Telegram settings through the app or edit your own file. Never publish that file.

Linux:

```bash
sudo apt install python3 python3-venv python3-pyqt5 python3-pynput python3-dbus ffmpeg curl
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-linux-lock.txt
.venv/bin/python scripts/fetch_desktop_tools.py --platform linux --output tools/linux
cp -n .env.example .env
./start_tray.sh
```

Windows source runs also need FFmpeg/FFprobe and Deno. The release builder can use the pinned local tools or download and verify them.

Windows:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-windows-lock.txt
.\.venv\Scripts\python scripts/fetch_desktop_tools.py --platform windows --output tools/windows
.\start_tray_windows.bat
```

[Run from Source Windows (offline)](docs/windows-offline-build.md).

## Launch Options

```bash
yt-harvester
yt-harvester --quick-download
yt-harvester --show-main
yt-harvester --start-tray
yt-harvester --start-window
yt-harvester --start-both
```

- `--quick-download` opens Quick Download. If another instance is already
  running, the request is handed to that instance.
- `--show-main` opens or raises the main window of the running instance.
- `--start-tray` starts in the system tray without a taskbar window.
- `--start-window` starts as a normal taskbar window.
- `--start-both` enables both tray and taskbar presence.

Internal packaged-build options:

- `--run-yt-dlp ...`
- `--run-script <script.py> ...`

Maintenance helpers:

```bash
python3 scripts/check_channel_sections.py --channel <url> [--timeout 45]
python3 scripts/mark_channel_archived.py --channel <url> --archive yt_archive.txt \
  [--videos-limit 5] [--shorts-limit 5] [--streams-limit 5]
python3 scripts/migrate_archive_details.py --archive yt_archive.txt \
  --details archive_details.jsonl --scan-dir <downloads> [--include-missing]
```

## Quick Download, X11, and Wayland

Windows uses a native global hotkey. Linux/X11 uses `pynput`. Wayland normally
blocks applications from registering global keys directly, so YouTube
Harvester can create a Cinnamon/GNOME system shortcut that runs
`yt-harvester --quick-download`.

Quick Download is always available from the tray menu and the Overview tab.
Clipboard monitoring works through the regular clipboard on Windows/X11 and
through `wl-paste` on Wayland when `wl-clipboard` is installed.

## Telegram

Telegram delivery can be turned off completely. When enabled, configure it in
Settings or in `.env`:

```bash
BOT_TOKEN=your-telegram-bot-token
CHANNEL_ID=your-telegram-channel-id
PROXY_URL=127.0.0.1:9050
```

`PROXY_URL` is optional. A Telegram failure never removes a successfully saved
local video.

## Pinned Components

These are the project's reviewed pins, not a claim that every installed copy uses them or that they are the newest upstream releases. Desktop dependency graphs are in `requirements-linux-lock.txt` and `requirements-windows-lock.txt`. Android pins/hashes are in `android/runtime.properties` and `android/gradle/verification-metadata.xml`.

| Component | Desktop development / Windows | Android |
| --- | --- | --- |
| yt-dlp | 2026.11.23 | 2026.11.23 |
| FFmpeg / FFprobe | 9.1 | 7.1.1 |
| Deno / QuickJS | Deno 2.9.8 | QuickJS 2026-06-04 |
| PyQt5 / Compose BOM | PyQt5 5.15.11 | Compose 2026.09.00 |
| Qt runtime | Linux 5.15.19 / Windows 5.15.2 | - |
| Room / WorkManager | - | 2.8.5 / 2.12.0 |
| Coil | - | 3.6.3 |
| PyInstaller / AGP / Gradle | PyInstaller 6.22.3 | AGP 9.4.1 / Gradle 9.8.0 |
| Kotlin Compose compiler / KSP | - | 2.4.20 / 2.3.12 |

Android retains the reviewed controlled Python 3.12.11, OpenSSL 3.5.2, FFmpeg 7.1.1, QuickJS 2026-06-04 and WebP/SharpYUV 1.6.0 runtime. Matching preferred sources and original notices are retained; see the [1.2.2 source delta](android/legal/SOURCE-REVIEW-1.2.2.md). Static 64-bit alignment checks do not replace testing on a 16 KB device.

[Component update record](docs/component-update-20261003.md) · [Native rebuild instructions](android/native/README.md).

## Building a Release

Desktop tags use `v*`; Android release tags use `android-v<versionName>` and a separate workflow. Android release signing requires the approved permanent certificate and a reviewed matching runtime-source bundle. Never put keys, passwords, tokens, or unsigned/private tester APKs into public artifacts.

Linux:

```bash
packaging/build_release.sh 1.2.2 1.2.2
```

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_release.ps1 `
  -Version 1.2.2 -MsiVersion 1.2.2
```

Android (JDK 17, Android SDK, Gradle Wrapper):

```bash
cd android
./gradlew testDebugUnitTest assembleDebug
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

[Android release and signing policy](android/RELEASING.md)

## Verification and Limits

1.2.2 checks: **266 desktop Python tests** (Linux: 12 skips; Windows: 32), **154 Android Python tests** (one skip), **151 JVM tests**, lint and four corrected unsigned APKs awaiting renewed signing. Emulator checks: 36 tests on API 26 and 38 on API 35, no failures. The previous signed R1 candidates remain preserved. Linux Qt: growing H.264/AAC playback, buffering/resume, reopen, final subtitles/chapters/cover. Windows Classic: CLI and visibility-fix tests passed; the clean GUI retest was deferred by the user. Windows Qt was not launched.

See the [1.2.2 verification scope and limits](docs/releases/1.2.2.md). Historical 1.2.1 device checks and screenshots are not fresh 1.2.2 acceptance.

[Android test plan](android/TEST-PLAN.ru.md).

## Licensing and Responsible Use

The **Android application module is GPL-3.0-only**, as approved by the owner; see [LICENSE](android/LICENSE), [NOTICE](android/NOTICE), and [the licensing record](android/legal/README.md). This does not change desktop or third-party licensing. Each bundled component retains its own license; the complete corresponding-source runtime bundle is still a public Android release requirement.

The application is not affiliated with YouTube, Google, Rutube, VK, Telegram, or yt-dlp. Use only media you are entitled to download and respect source-service terms and applicable law. Keep credentials and backup passwords private.

## Thanks

Special thanks to Dmitry **'Minion' Pororiliy** for invaluable help beta-testing
the Windows version.

A Harvester from **Command & Conquer: Red Alert** has been added to the program
logo. 🙂

See the [English changelog](CHANGELOG.md) for the complete release history.
