# FoxicMP: Linux Integration, 2026-11-21

The 2026-11-22 extension supersedes the original codec/container eligibility
below: see [API profiles, additional formats and combined files](foxicmp-profiles-20261122.md).

## Interface

The current-download thumbnail shows a translucent rotating ring while the
preview buffer is being prepared. Once both initial track indexes and at least
ten seconds of confirmed packets are available (or the full duration for shorter
videos), it becomes a gently animated icon-only Play button. No player GUI is
started before the user clicks it. The click writes a private local request;
player startup and API calls run outside the Harvester GUI thread.

## Download And Playback

The Linux adapter uses the selected yt-dlp zip application's own Python package,
preserving its version, options, headers, proxy, retries and selected formats.
Unrecognized wrappers and non-importable executables keep their normal download
path. The existing Windows adapter is retained, not replaced or enabled.

One HTTP writer per track downloads video and audio concurrently into a private
session directory. The same bytes feed preview playback and the usual FFmpeg
merger. Aggregate progress and the original video identity are propagated to the
main window, including the skip-download control.

Title and chapters are saved before media starts. Available downloaded cover
images and up to four selected subtitles are copied into immutable local
resources. VTT subtitles are converted to UTF-8 SRT for preview; the normal
download/postprocessing settings remain unchanged. Missing optional sidecars do
not fail the primary download.

Compatibility correction found during real-player testing: this Qt build accepts
`coverResourceId` in schema validation, but its separate-track playback bridge
requires exactly one resource per media/subtitle track. An additional cover
resource rejects the entire session (`unsupported_media`). Therefore the cover
stays in Harvester's private session/card and is embedded in the final MP4; it is
not published to this progressive player profile. The first selected SRT is marked
as the default subtitle track, so it loads without requiring a menu selection.

The preview HTTP writers use fixed 64 KiB reads. Auto-growing HTTP reads could
otherwise hold received bytes awaiting another network burst and unnecessarily
delay Play readiness during a stall. This setting only affects preview writers.

The bridge publishes schema 2, exact decimal counters and SHA256-covered confirmed
ranges. Heartbeats continue during download stalls. A lost start reply is
reconciled through the reader registry instead of blindly creating another reader;
lost update replies retry the identical revision. Completion does not detach an
active player: it may read to natural EOF. Cancellation requests reader release.
Unknown reader state never permits source deletion. Preview session files are
currently retained for recovery/diagnostics and excluded from the ordinary temp
cleanup; they are not automatically purged by this integration.

Closing the media session is handled through the persistent reader registry
before pending updates or playback status calls. A confirmed release restores
Play while the writer is active. If the entire player process exits, its missing
API restores the explicit reconnect control without manufacturing a release
receipt or launching another GUI automatically. On the next user click, the
player is restarted and its native registry must confirm the old lease is
released before a fresh reader can start. Unknown reader identity remains an
error and all source files are retained. Old final-release markers are cleared
before a new reader starts, so they cannot falsely acknowledge its file closure.

Acceptance repeated two actual Linux player-process exits/restarts during one
AV1/AAC HTTP download, with a distinct reader after each explicit click. Chapters
and default SRT survived both restarts, each HTTP resource was downloaded once,
and buffering/resume, final mux and natural reader release passed. Evidence:
`dist/qa/foxicmp-reopen-20261121-av1.json` (generated media, not a new YouTube run).

## Supported First Profile

- Linux Qt FoxicMP with schema-2 API and reader leases.
- A known-duration, non-live, non-DRM pair: H.264 or AV1 MP4 video and AAC-LC audio.
- Separate direct HTTP/HTTPS fMP4 streams, known lengths and usable initial indexes.
- FFmpeg plus ffprobe available to Harvester.
- No quality downgrade to obtain a preview-compatible format.

Other codecs/containers, HLS/DASH fragments, multiple audio tracks, Windows and
Android are not enabled by this Linux bridge. Unsupported downloads continue
normally and the thumbnail retains a disabled Play icon with an unavailable
tooltip, rather than silently hiding all preview controls. A missing/pending
manifest shows the loading ring; stale/unsupported broker status never enables
Play. Wire-size/integrity limits can also disable
preview for very large sessions without failing their download.

The user's `399+140` YouTube download exposed the original H.264-only gate:
AV1 was selected without a quality downgrade, but the adapter fell back to normal
sequential downloading. The schema-2 writer now retains AV1 (`av01`) identity in
the snapshot and checks the matching initial MP4 sample entry. Legacy Windows
eligibility remains unchanged. Native FoxicMP still probes and validates the
actual codec configuration on explicit playback.

Private session roots on VirtualBox/shared Windows folders may not support Unix
permissions. When the temp session root is not private, Linux uses
`YTD_CACHE_DIR/foxicmp-sessions` instead. The GUI accepts only these two known
roots, with the same owner/mode checks; no path-security checks were relaxed.
Session files remain retained until an explicit future cleanup policy handles
reader leases. Ordinary final output still goes to the original destination.

Regression acceptance includes real AV1 decoding of generated media over local
HTTP: two incomplete sources, chapters, default SRT, buffering/resume, final
MP4 with embedded subtitles/cover, archive recording, and exactly one HTTP
request per source. This test forces a non-private temp session root to exercise
the local-cache fallback. It is not a live YouTube AV1 verification.

## Local Player

The local executable is `FoxicMP/foxicmp-qt` beside Harvester. It was copied from
`/media/sf_Studio/Programs/MPMY-src/_bin/FoxicMPQt-linux-x64/foxicmp-qt` together
with its worker and GPL license, without the user's INI/profile or backups.
Executable SHA256: `1f3a871df23e64642d05132b071c10a6a328897c9665b999f4adecb62c47bcf1`.
This local binary directory is excluded from git and automatic source exports.
It is not a published/repackaged FoxicMP release. Debian packaging includes the
bridge/SDK, not an unverified player binary/source distribution.

Each playback session uses a separate profile, leaving the user's player profile
unchanged. A current compatible player must also be installed beside packaged
Harvester installations.

## Checks

Unit/Qt tests cover readiness gating, thumbnail state/geometry, explicit clicks,
private paths, stale status, hashes, reader reconciliation, retry revisions,
release acknowledgements, optional sidecars and progress identity.

Local HTTP tests exercise concurrent requests, preserved headers/rate limits,
unchanged media streams, successful merge/archive recording and merger failure.
The schema-2 path is also tested with the selected yt-dlp 2026.10.26 package.

The opt-in real-player test generates its own media and isolated muted profile:

```sh
YTD_FOXICMP_ACCEPTANCE=1 QT_QPA_PLATFORM=offscreen \
    .venv/bin/python -m unittest tests.test_foxicmp_player
```

An actual playback run passed with both sources physically incomplete, applied
chapters, buffering/resume, writer completion, natural EOF and explicit file
closure. Expanded testing now verifies actually loaded/default SRT tracks and the
locally retained cover. An end-to-end test runs the real yt-dlp adapter against a
local HTTP server, holds back the remaining video/audio bytes, starts the real
player, waits for buffering, releases the tail and verifies natural EOF. The final
MP4 is checked with ffprobe for both chapters, an embedded subtitle stream and an
attached picture; archive recording and exactly one download per source are also
asserted. Tests use generated media, not a live YouTube/VK/Rutube extraction.
Neither this test nor archive checks establish support for every YouTube/VK/Rutube
format. No release has been published.

## Real YouTube Acceptance

The real YouTube test passed on `https://www.youtube.com/watch?v=aircAruvnKk`
(3Blue1Brown, "But what is a neural network? | Deep learning chapter 1").
Original YouTube metadata selected H.264 720p format `298` and AAC-LC `140-8`;
fixed `134+140` is not available on every video and is not required by the adapter.
All 12 original chapters were applied and the original English human-authored
subtitles were loaded as the default SRT track. Playback advanced from 3.15 to
18.383 seconds while both original streams remained physically incomplete. The
original cover was retained locally. This was an actual CDN download, not a local
HTTP fixture or generated video.

The test used the existing Happ SOCKS proxy on localhost:10808 because direct
DNS resolution for YouTube failed in the execution environment. No system DNS,
VPN, proxy settings, user queue or user download archive were changed. The test
was intentionally cancelled after the playback checks; reader release was
explicitly acknowledged. This test does not claim a full download or final mux
of that real video. Machine-readable results are retained locally at
`dist/qa/foxicmp-youtube-20261121.json`.

An additional real test on `https://www.youtube.com/watch?v=K5KVEU3aaeQ` loaded
the video and its 44 chapters but exposed subtitle limitations. Its 912123-byte
automatic WebVTT converts to a 484744-byte SRT. Harvester now permits bounded
VTT input up to 4 MiB and applies the player's 512 KiB size limit to the converted
SRT, instead of incorrectly rejecting the VTT before conversion. A regression
test covers this case.

The old player rejected that long auto-caption SRT because it contains empty
service cues/leading blank lines and more than 4096 cues. This has now been fixed
in FoxicMP's shared validator: its bounded profile accepts 4 MiB/65536 cues and
canonicalizes blank lines while preserving visible text, indices and every
original timing line. Harvester permits up to 16 MiB of input VTT and applies
the 4 MiB limit to the converted SRT. It does not drop or merge caption events.

The real course was retested successfully with the new Linux build: all 44
chapters and all 5251 automatic English SRT cues loaded, playback advanced from
3.1031 to 18.1848 seconds with both streams still incomplete, and every nonblank
source line (text, index, timing) matched the player's checked copy. Explicit
release succeeded after intentional cancellation. The result is recorded in
`dist/qa/foxicmp-youtube-long-srt-20261121.json`. The tested binary and matching
worker are installed both beside Harvester and in the Linux player's source
installation; old executables are retained for rollback and user INI hashes
were unchanged. Windows binaries have not been rebuilt or runtime-tested.

New Linux EXE SHA256:
`c1d48638c01479114470ee6b5644ac5ed7811b0db36d338a6eb02e3653a752e4`.
Native CTest and 23 native boundary/real-SRT checks passed, including ASan/UBSan
with leak checking disabled in the ptraced execution environment. Cover display
inside the progressive player remains unsupported as described above.

The explicit manual runner `tests/run_foxicmp_youtube_acceptance.py` takes fresh
private extractor metadata, downloads the original streams/sidecars, validates
actual playback state and stops only its own test session. It never runs during
ordinary unit-test discovery and never persists signed CDN URLs in its report.

## Twelve-Format GUI Acceptance, 2026-11-25

The same twelve generated, 30-second fixtures used for the Windows Classic
matrix were tested through the real Linux Harvester entry point
`start_tray.sh`, not by importing its GUI into a test process. Playback was
started and reopened by clicking the thumbnail Play button. The player was
discovered beside Harvester at `FoxicMP/foxicmp-qt`, with no player override.
Its SHA256 remains
`c1d48638c01479114470ee6b5644ac5ed7811b0db36d338a6eb02e3653a752e4`.
Neither this binary nor production integration code was changed for this check.

This was a controlled loopback HTTP download, not a fresh YouTube/CDN test.
Each media response supplied only its initial prefix and withheld its tail
until after playback, graceful player closure, reopening, and buffer exhaustion.
The real yt-dlp adapter, preview provider, local remux when selected by the API,
and normal final postprocessors were used. There was one HTTP media request
per original track. Combined inputs were downloaded as one file; any local
splitting/remux was performed by the normal integration, not the test driver.

The test used a private Xvfb display, D-Bus session, PulseAudio null sink,
configuration/cache/data directories, queue, archive and player profiles.
Actual native video/subtitle screenshots, API state/decoder counters, and
non-silent PCM from that private sink were checked. Native process exits were
verified using strace. No user desktop input, audio controls, file associations,
saved player selection, Windows session or Windows Qt were used. All 16 guarded
paths, including existing Harvester and player settings, matched their baseline
hashes/absence after every case. No restoration over live user settings occurred.

| Input | Initial Playback, SRT, Chapters | Close And Reopen While Incomplete | Buffer Resume And Final Lifecycle |
| --- | --- | --- | --- |
| Separate H.264 / AAC | PASS | PASS | PASS |
| Separate VP9 / Opus | PASS | PASS | FAIL: preview stopped after buffer exhaustion |
| Separate AV1 / Opus | PASS | PASS | PASS |
| Separate HEVC / AAC | PASS | PASS | PASS |
| Separate H.264 / Opus | PASS | PASS | PASS |
| Separate VP9 / AAC | PASS | PASS | PASS |
| Separate AV1 / AAC | PASS | PASS | PASS |
| Separate VP8 / Vorbis | PASS | PASS | PASS |
| Combined H.264 / AAC MP4 | PASS | PASS | PASS |
| Combined VP9 / Opus WebM | PASS | PASS | PASS |
| Combined AV1 / Opus MP4 | PASS | PASS | PASS |
| Combined HEVC / AAC MP4 | PASS | PASS | PASS |

The full run therefore has **11/12 complete scenario passes**, not a clean
12/12 acceptance. All twelve started with physically incomplete source files,
loaded the default English SRT converted from VTT, applied both chapter titles
and times, rendered nonblank native video, emitted audio, and reopened through
Harvester with a new player PID. Independently probing all twelve final files
confirmed two chapters, an embedded subtitle and a cover. All original media
SHA256 values matched the fixture corpus; every private queue emptied and each
video ID appeared exactly once in its private archive. The final download also
succeeded for the failed VP9/Opus preview case.

### VP9/Opus Finding

In the failed separate-stream case, `playback.json` retained
`local_remux_unclosed_fragment` even after both remux outputs became complete.
Their final parsed closed prefixes equal their physical lengths: video
1654174 bytes, audio 598898 bytes. The player's published snapshot remained
at revision 1 with only the initial prefixes; it eventually reported a stopped,
released reader rather than continuing playback. This is not evidence that
VP9/Opus decoding is unsupported: initial playback, subtitles and reopening
worked, and the combined VP9/Opus case passed.

The likely race is in `LocalRemux._publish`: it parses a growing prefix before
polling the worker, then compares that earlier prefix with a later file size
after worker completion. A transient mismatch sets a persistent error. This
explanation is an inference from the code and retained files, not a proven
native-decoder fault. The failure evidence is retained; no production fix was
silently applied or failure reclassified as a pass.

A separate rerun of only VP9/Opus, with unchanged source/player hashes and the
same fixture corpus, passed the entire scenario. Its evidence is at
`dist/qa/harvester-formats-linux-20261125/recheck-vp9-opus/summary.json`.
Both runs verified unchanged protected settings. This establishes an
intermittent failure, not a clean VP9/Opus acceptance or a proven fix: the first
matrix remains 11/12, with an additional successful 1/1 diagnostic rerun.

### Boundaries And Reproduction

- The cover is visible in Harvester, retained locally and embedded in the final
  file. Cover rendering inside this progressive Qt player remains unsupported;
  that feature is not a PASS in this matrix.
- An earlier long-path pilot returned 65560 bytes from API discovery, exceeding
  the client's 65536-byte limit. The completed matrix used short `/tmp` paths.
  This does not fix or accept long-path discovery support.
- The corpus has one English subtitle track and two chapters per file, software
  video output and generated content. It does not certify all subtitle codecs,
  GPUs, live/DRM streams, network services or the full expanded FoxicMP catalog.
- The four harness unit tests and twelve applicable focused regression tests
  passed; one Windows-only test was skipped. Ruff and shell syntax checks passed.

The opt-in runner is `tests/run_harvester_linux_formats.sh`, backed by
`tests/run_harvester_linux_formats.py`. It requires Xvfb/xvfb-run, xdotool,
xwininfo, xauth, strace, PulseAudio utilities and the existing Python environment.
For this run, Xvfb/xdotool packages were extracted into
`/tmp/yth-linux-qa-tools/root`, without installing system packages.

```sh
bash tests/run_harvester_linux_formats.sh \
  --fixtures dist/qa/harvester-formats-windows-20261122/fixtures \
  --work /tmp/lf7
```

Choose a new, short work directory for each run. Durable evidence, including
`summary.json`, per-case results, screenshots, receipts, traces and final files,
is mirrored at `dist/qa/harvester-formats-linux-20261125/full/`. Original paths
inside the evidence still refer to `/tmp/lf7`; they have not been rewritten.
Private settings backups are excluded from that full-run evidence mirror.
