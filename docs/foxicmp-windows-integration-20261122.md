# Windows FoxicMP Integration, 2026-11-22

> Scope update, 2026-11-23: future Harvester download acceptance is Windows
> Classic only; Qt is tested only on Linux. Windows Qt sections below are
> historical evidence, not required current acceptance. The installed Qt
> binary, personal profiles and persisted player selection were not removed
> or silently changed. See the revised [specification](foxicmp-expansion-spec-20261122-ru.md)
> and [two-edition counts](foxicmp-integration-scope-20261123.json).

> Latest Classic result: all 12 distinct offline format combinations now have
> passing evidence on unchanged installed binaries: nine in run 13 and the
> three remaining cases in `installed-format-fixed-15-classic`. This is not
> a single clean full run or full specification conformance. Windows Qt was
> not launched in the recheck; settings and registry preservation passed.

## Implementation

Windows now uses the same schema-2 profile planner, concurrent HTTP writers,
stream-copy preparation, SHA-256 publications and explicit-click broker as Linux.
This replaces enabling the old provider-owned v1 pipe for new Windows downloads.
Legacy recovery retains the old provider only for actual old session documents.

The Windows Settings page offers `Qt / Windows Classic` (automatic Qt-first
filename lookup), `Qt`, and `Windows Classic`. The choice is persisted as
`foxicmp_edition` and passed to downloader children as `YTD_FOXICMP_EDITION`.
An explicitly selected but absent edition does not silently choose the other.

Classic now supports live SRT when its API advertises
`schema2Playback.subtitles.emptyLabel=true`. The player fix accepts an empty
subtitle display label without relaxing filesystem-path validation. Harvester
enables SRT for that capability; older Classic binaries keep the safe
`liveSubtitles=false` workaround. Qt retains live SRT without needing this
Classic-specific capability. Native shared-resource combined profiles still do
not carry SRT; Harvester now prefers an advertised separate-track stream-copy
profile for combined inputs, which also enables live SRT for those inputs.

Place a compatible clean distribution alongside Harvester:

```text
YouTubeHarvester.exe
FoxicMPq/FoxicMPq.exe
FoxicMP/FoxicMP64.exe
```

`foxicmp-qt.exe`, `FoxicMP.exe` and same-directory EXE variants are also recognized.
Advanced/test overrides may set `YTD_FOXICMP_PLAYER` to an exact executable.
There is no PATH or arbitrary installed-program search. A missing/unsupported
API leaves normal downloading available. Exact advertised codec profiles, not
the edition name, govern eligibility.

The Qt player gets a private per-session profile. Classic advertises
`profileSelectable=false`; the broker respects its existing portable profile
and never writes a test INI to a user's installed application. Running another
video in that player is not silently replaced (`replace=false`).

## Windows-Specific Safety

- The upstream standard-library named-pipe transport is packaged and imported
  relatively. It verifies the server account, uses bounded overlapped I/O and
  does not resend a partly delivered request on a timeout.
- Preview roots must be on local fixed volumes. Reparse-point ancestors,
  non-user ownership and ACL grants to other accounts are rejected.
- A newly created root gets a protected current-user ACL and owner. An existing
  public root is not silently repermissioned: the broker tries the local cache.
- Windows `os.kill(pid, 0)` is not used for writer liveness. A query-only process
  handle checks status without terminating the writer.
- JSON readers share DELETE while atomic replacements retry short scanner
  conflicts. Windows manifests are not made read-only through POSIX chmod.
- FFmpeg/FFprobe use their `.exe` names and do not create console windows.
- Schema-2 providers record PID/birth identity so restart recovery does not
  create duplicate legacy providers for an active schema-2 writer.

For a standalone Windows yt-dlp EXE the adapter uses Harvester's shipped
importable Python package; a PE executable is not treated as a Python zipapp.
Unknown option parsing falls back to the original command. This is not a claim
that an independently updated standalone EXE always matches the bundled package.
Frozen Windows packaging already collects yt-dlp and ships `scripts/`; optional
clean player folders are copied locally without INI files, and no player is
downloaded during an offline build.

## Offline Acceptance

`tests/run_foxicmp_offline_acceptance.py` creates a local HTTP server on
`127.0.0.1` and blocks external socket connections in its Python downloader.
It replays complete generated fixtures, deliberately holds their HTTP tails,
and exercises the real adapter and installed player executable. It does not
extract YouTube/VK/Rutube metadata or rely on DNS/internet access.

The matrix covers H.264/AAC, VP9/Opus, mixed AV1/Opus, and combined MP4. Checks
include playback before completion, chapters, selected SRT on separate paths,
buffering/resume, optional normal-close/reopen, final embedding of cover and
subtitles, unchanged originals, one GET per selected media source, one archive
entry and explicit reader `filesClosed` acknowledgement.

Generate the fixtures on Linux before transferring them:

```bash
.venv/bin/python tests/run_foxicmp_offline_acceptance.py --prepare /tmp/harvester-offline-fixtures
```

On Windows, with already available FFmpeg, Python dependencies and a compatible
player, run each edition separately in a NEW work directory:

```powershell
python tests/run_foxicmp_offline_acceptance.py `
  --fixtures C:\PrivateQA\fixtures `
  --player C:\PrivateQA\qt\FoxicMPq.exe `
  --work C:\PrivateQA\qt-run `
  --ffmpeg C:\Tools\ffmpeg.exe --ffprobe C:\Tools\ffprobe.exe --reopen
```

Use an independent copy for Classic and write `ContextMenuPrompted=1` and
`ContextMenuEnabled=0` to that COPY's INI before its first GUI launch. Keep
installed EXE/INI hashes and HKCU FoxicMP command/icon registrations unchanged.
Do not alter user installations to make a test pass. Test data are retained if
reader release becomes uncertain.

## SRT Fix Verification

The original apparent stall was an unhandled C++ exception, not an infinite
buffering wait. Windows reported `0xe06d7363`; a guarded debugger attached only
to a directly owned private test child located the throw at
`CHarvesterSession::SubtitleFiles`, called by `UpdateHarvesterPlayback`.
`Wide()` rejects zero-length filesystem paths, but was also called on a valid
empty optional subtitle label. The fix special-cases only that label.

Fixed Classic EXE SHA-256:
`67ac88bbaa9e835249454afcb0e77c751e669e249dbc7e0771015707946ec84c`.
This ordinary QA build contains no forced-include crash handler or debugger.
Source changes are in the local FoxicMP checkout, not just in a binary patch.

The fixed native Windows matrix `classic-srt-final-29` passed all four cases:
H.264/AAC, VP9/Opus, AV1/Opus and combined MP4. All three separate pairs loaded
live SRT with an empty display label. H.264/AAC included normal close/reopen;
all cases checked buffering/resume, two chapters, unchanged originals, one GET
per original, final subtitles/cover, exactly-once archive and explicit closed
reader receipts. Combined MP4 retains its pre-existing no-live-SRT limitation.

`classic-srt-late-30` additionally passed late SRT publication after playback
had already started, with close/reopen. `qt-srt-regression-30` passed the same
H.264/AAC workflow with a Russian SRT label. `classic-srt-unicode-31` also
passed the Russian label, normal close/reopen and a screenshot of the owned
Classic window: the caption was visibly rendered at 1.32 seconds while the
HTTP tails were still withheld. Results are retained under the
same private Windows QA root and in `dist/qa/foxicmp-classic-srt-20261122.json`.

Harvester also now treats `player_closing` as a transient response for read-only
queries. Closing is never a release acknowledgement. The broker retains the
reader and all source files; only a fresh click may reconnect. Startup waits
for a closing endpoint to disappear and uses Classic `/new /nofocus` so an
unrelated open installation is not reused. Start/update/release commands are
not blindly retried after an ambiguous disconnect.

Regression subsets: Windows 58 tests, 57 passed/one POSIX skip; Linux 58 tests,
55 passed/three Windows skips. The cases use real Windows binaries and actual
loopback HTTP, not online YouTube/VK/Rutube extraction or a rebuilt Harvester
installer. Diagnostic builds and crash traces are not acceptance binaries.

Final audit again matched all seven installed EXE/INI hashes and all 158 HKCU
FoxicMP registration keys. All four task names used in this investigation were
removed; no QA process remained. Old crash/recovery data were retained.
`dist/qa/FoxicMP64-SRT-fixed-20261122.exe` is the verified EXE artifact, not a
standalone installer: its matching runtime/DLL distribution remains in the
private Windows `players/cs` folder. Installed player distributions were not
overwritten. The actual rendered-caption evidence is
`dist/qa/foxicmp-classic-srt-frame-20261122.png`.

The following sections retain the initial compatibility-mode evidence;
their disabled-SRT rows describe older binaries, not the fixed build above.

## Initial Verification Status

The user authorized transfer/testing on Windows `192.168.11.1`. Tests used
private copies under `%LOCALAPPDATA%\YTD-FoxicMP-QA\20261122`, in the logged-in
Windows desktop through one-shot tasks. Windows downloaded no dependencies
from the internet; fixtures and offline wheels were transferred from Linux.
The player was muted, so decoder I/O and a moving native clock do not constitute
a physical speaker-output measurement.

The Qt build passed the complete four-case matrix in `qt-final-3` before the
Classic workaround. A final repeat with the current source is recorded in
`qt-accepted-13`; Classic's compatibility-mode matrix is `classic-accepted-13`.
Machine-readable results and baseline comparisons are retained in
`dist/qa/foxicmp-windows-20261122-results.json` (not a release artifact).

| Offline case | Qt playback | Qt live SRT | Classic playback | Classic live SRT |
| --- | --- | --- | --- | --- |
| Separate H.264/AAC | Passed | Passed | Passed | Disabled workaround |
| Separate VP9/Opus | Passed | Passed | Passed | Disabled workaround |
| Mixed AV1/Opus | Passed | Passed | Passed | Disabled workaround |
| Combined H.264/AAC MP4 | Passed | Existing profile limitation | Passed | Existing profile limitation |

Both final matrix processes exited 0. All eight cases verified partial-file
playback, buffer exhaustion/resume, two chapters, unchanged originals, exactly
one media GET per source, exactly-once archive, final subtitle/cover embedding,
and an explicit closed-files receipt. H.264/AAC additionally verified normal
player close/reopen. Classic's four passes apply only to the documented
compatibility mode, not to live SRT or unrestricted codec support.

Tested player executable SHA-256:

- Qt: `80c7c18ce904beff656247cbc2438a991015d708712cdc7449cd05a52c41c1f2`.
- Classic: `1b20c195c66b21f4ddd73c6afd27c1794c0f012b2b39ce8faec47e7206a3e475`.

Native Windows Harvester GUI checks passed, including edition selection, the
thumbnail overlay, animation and explicit Play. The screenshot is retained at
`%LOCALAPPDATA%\YTD-FoxicMP-QA\20261122\gui-native-2.png`.

Focused regression suites were also run on both operating systems. The final
Linux subset ran 54 tests, 51 passed and three Windows cases were skipped.
The final Windows subset ran 54 tests, 53 passed and one POSIX case was skipped,
using local FFmpeg/FFprobe and importable yt-dlp. An environment-dependent unit
test was corrected to inject its advertised capabilities rather than require
a player installation in a test that intentionally fails provider startup.
The earlier broader Linux pass ran 212 tests, 203 passed and nine skipped,
excluding the pre-existing README token/layout case. These are separate from
native player acceptance. Syntax/undefined-name Ruff checks passed; the full
user-level style rules still report existing formatting/style findings.

Read-only discovery of the user's installed, older players found:

- `C:\FoxBroxer\Prg\FoxicMPq\FoxicMPq.exe` returns
  `{"platform":"windows","supported":false,"version":1}` for API discovery.
- The installed `FoxicMP64.exe` CLI discovery did not finish within 10 seconds.

Those installed binaries are not validated integration targets and were not
replaced. Tested copies came from the local player source workspace. The
Classic test copy received the existing DirectX runtime DLLs from its installed
distribution; this did not fix the SRT issue. No player source was edited.
No new Windows Harvester EXE/MSI was built, installed or published in this task.

Final safety audit: all seven baseline installed EXE/INI files matched their
original SHA-256; all 158 captured HKCU FoxicMP shell/command/icon keys matched
their original values (independent of enumeration order). Both one-shot QA
tasks were removed. No QA player/provider processes remained. Test media and
reader diagnostics were retained; no unknown reader was treated as released.

## Classic SRT Reproduction

Without the workaround, H.264/AAC, VP9/Opus and AV1/Opus all passed native
`probe` but stalled at `state=buffering`, `positionSeconds=0`. Their confirmed
buffers contained about 11-13 seconds; decoder byte counts remained close to
initialization-header sizes. The same inputs passed in Qt.

Diagnostic controls retained on Windows:

- `classic-latest-8`: H.264/AAC with SRT, failed to start.
- `classic-formats-final-10`: VP9/Opus and AV1/Opus with SRT failed; combined
  MP4 passed without a live subtitle resource.
- `classic-without-srt-11`: the same separate H.264/AAC without live SRT passed
  playback, normal close/reopen, buffering/resume, final chapters/subtitle/cover,
  unchanged originals, exactly-once archive and explicit files-closed checks.
- `classic-late-srt-12`: VP9/Opus first played without SRT, then the SRT update
  did not complete. Native status stayed at revision 1. Delaying attachment
  alone is therefore not a validated fix.

This establishes an SRT-related Classic failure, not its exact C++ root cause.
Neither adding DirectX DLLs nor testing a Null renderer fixed the original
case. A separate stream-copy mux fallback was considered but not implemented:
it would add another pipeline while losing the same live-SRT feature.

To reproduce with the current Harvester workaround explicitly bypassed, use
the ordinary offline runner command above with Classic and append
`--cases h264-aac --diagnostic-classic-srt`. For the delayed-attachment control,
append `--cases vp9-opus --diagnostic-late-subtitles`. Both diagnostics are
opt-in; they are not successful production acceptance results.

The FoxicMP developer should investigate Classic graph construction and SRT
publication/materialization, including `ClassicProgressiveApi::Handle(start /
update)`, `CHarvesterSession::Publish / SubtitleFiles`, and
`CMainFrame::UpdateHarvesterPlayback`. Required regression: start with a
complete optional SRT, attach it after start, close/reopen, keep both A/V clocks
moving, then acknowledge closed readers. Remove the Harvester compatibility
restriction only after those native tests pass for all three separate pairs.

The current player's existing combined-file limitation still applies: separate
subtitle/cover resources are not published for that progressive profile; normal
final embedding remains enabled. An advertised profile is not a guarantee of
every codec configuration, every online service or physical audio/video output.
No Windows YouTube/VK/Rutube online extraction test was performed: Windows had
no internet. The cases above replay generated media over real loopback HTTP.

## Installed Classic And Harvester GUI Acceptance

The subsequent user-authorized installation replaced Classic at
`C:\FoxBroxer\Prg\FoxicMP\FoxicMP64.exe` with SHA-256
`67ac88bbaa9e835249454afcb0e77c751e669e249dbc7e0771015707946ec84c`.
Its matching DLLs, workers, runtime manifests and dependency licenses were
deployed from the already verified private distribution. Test profiles,
integration diagnostics and QA history were not copied into the installation.
The old/replaced files and exact personal-file backups are retained at
`%LOCALAPPDATA%\YTD-FoxicMP-QA\20261122\installed-classic-backup-20261122`.
`install.json` records every old/new hash and newly introduced file.

`installed-classic-gui-02` and `installed-classic-gui-03` both exited 0.
They used the real current Harvester main window, cover Play signal, real
download adapter/broker and the installed Classic. The runner did not prelaunch
the player through the SDK; only read-only CLI discovery preceded the click.
GUI data/configuration were isolated, and global hotkey/autostart registration
were disabled in the test harness. The five principal Harvester source modules
on Windows matched this checkout byte-for-byte. This is a current-source GUI
acceptance, not a test or rebuild of an installed packaged Harvester EXE.
The installed player location was supplied explicitly through
`YTD_FOXICMP_PLAYER`; automatic app-relative distribution lookup is unchanged.

Both cases started with visible live SRT, two applied chapters and incomplete
original A/V files; the second used a Russian display label. In that case both
initial and reopen clicks recorded video 1,179,648/2,507,116 bytes and audio
196,608/490,887 bytes. An owned-window screenshot confirms rendered captions
at about 1.28 seconds while the HTTP tails were still held. Normal close and
fresh GUI Play reopened playback. Buffer exhaustion/resume, explicit
`filesClosed`, final subtitles/chapters/cover, original hashes, single media
GETs and exactly-once archive registration all passed. No online extractor
was used; only generated loopback HTTP fixtures were replayed.

All six original INI/history/playlist/backup hashes match after acceptance.
The INI itself remained unchanged; only test-induced history and playlist
entries needed restoring from backup. The five captured Qt installation files
and all 158 captured HKCU shell keys are unchanged. The temporary one-shot
installation acceptance task was removed. The first GUI harness attempt
stopped on a missing private status directory before player launch; creating
that directory fixed the test setup, not a player issue.

Evidence in this checkout:

- `dist/qa/foxicmp-installed-classic-20261122.json`
- `dist/qa/foxicmp-installed-classic-subtitles-20261122.png`
- `dist/qa/foxicmp-installed-harvester-play-20261122.png`

Focused Linux regression: 52 tests, 49 passed and 3 Windows-only skips. Actual
Windows GUI/native acceptance is the two successful runs above, not those
Linux unit tests. No application release was published.

## Installed Packaged Harvester Acceptance

The subsequent request built and installed Harvester itself, rather than
reusing the source GUI. Final installation:
`%LOCALAPPDATA%\Programs\YouTube Harvester\YouTubeHarvester.exe`.
Its per-user Inno Setup installer completed with exit 0 and created shortcuts.
Existing Local/Roaming Harvester data were backed up before installation at
`%LOCALAPPDATA%\YTD-FoxicMP-QA\20261122\harvester-user-backup-20261122`.

Final hashes:

- Harvester EXE: `456f69b7456f53e675c44d78753e1698e1a65a7b567314a21a6108823f4b642e`.
- Installer: `ed758f8d7a10a9a94ff499dbb3ddc0444f0bd7be5b3aab6cbe3a7b2ee6abf46f`.
- Classic remains `67ac88bbaa9e835249454afcb0e77c751e669e249dbc7e0771015707946ec84c`.

Build fixes required by the packaged workflow:

- Frozen player lookup now includes the EXE directory as well as `_internal`.
  No arbitrary installed-program or PATH search was added.
- Packaging collects the `scripts` submodules used by dynamically dispatched
  helpers. The Windows launcher selects Python 3.11 for the existing lock.
- Windowed helpers recover inherited redirected stdout/stderr through owned
  duplicate Windows handles. They do not allocate a console or close the
  original handles. Without a redirected handle, output falls back to NUL.
  The unavailable default Python streams are a documented
  [PyInstaller windowed behavior](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html).
- A Windows player child explicitly requests `SW_SHOWNOACTIVATE` in STARTUPINFO;
  the subsequent explicit playback request activates it. This addresses the
  hidden Classic window observed in the packaged workflow. The show mode is
  defined by [Microsoft's ShowWindow documentation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-showwindow).

The installation's app-relative `FoxicMP` directory is an NTFS junction to
`C:\FoxBroxer\Prg\FoxicMP`. This machine-local installation step retains the
existing Classic executable, INI, API profile and shell registrations. It does
not put that machine-specific junction or a personal INI into the installer.
The generic installer still requires provisioning a compatible player locally.

`installed-harvester-final-01` exited 0 with the final EXE installed. The test
posted clicks to the owned Harvester window's ordinary download and cover Play
buttons. Harvester launched its own packaged `downloader.py`,
`progressive_download.py` and schema-2 broker processes; their executable paths
and command lines are recorded. No source GUI was imported, no status JSON was
manufactured, and no exact-player environment override was used. The compatible
installed Classic was resolved through normal app-relative lookup.

Offline metadata came from the existing `--load-info-json` yt-dlp option and
media came from generated loopback HTTP fixtures, not an online YouTube
extractor. The real backend wrote the status, archive, queue and final media.
At both first Play and reopen, video was 1,179,648/2,507,116 bytes and audio
196,608/490,887 bytes. Native playback moved beyond one second with loaded SRT
and two applied chapters. The screenshot shows rendered captions. Crucially,
the final test never showed/moved the Classic window using helper commands:
`windowShownWithoutTestAssistance=true`.

Normal close/reopen, buffer exhaustion/resume, explicit native `filesClosed`,
final chapters/subtitle/attached cover, exactly-once archive registration,
single original media GETs and an empty processed queue all passed. GUI and
backend exit codes were both 0. Original A/V SHA-256 values matched fixtures.
The deliberately held HTTP tails require a test-only 120-second socket timeout;
the production 15-second default was not changed. Earlier diagnostic attempts
and their failures remain in the Windows QA directory; they are not counted as
successful final acceptance.

After testing, all eight original Harvester user-file hashes and all six
Classic personal-file hashes match their backups. Seven added QA-only history
records were identified by path; every original history record was unchanged.
Only QA playlist/history and two test-moved window fields needed restoration.
All 158 captured shell keys and five captured Qt files also match. The one-shot
acceptance task was removed; owned installed GUI/player/backend processes ended.

Regression: Linux 81 tests, 77 passed/4 platform skips; Windows 14/14 passed.
Windows build and dependency installation used only local inputs. Wheels and
the pinned, SHA-256-verified Deno archive were prepared on Linux. No release was
published, no Android runtime/APK was rebuilt, and no Qt player was replaced.

Final artifacts in this checkout are under
`dist/qa/harvester-windows-20261122/final/`: installer, build-source snapshot,
`report.json`, `acceptance.json`, `final-safety.json`, `installation-final.json`,
`classic-subtitles.png`, and `harvester-ready.png`.

## Installed Qt Player With Packaged Harvester

The next user-authorized step updated Qt at
`C:\FoxBroxer\Prg\FoxicMPq\FoxicMPq.exe` using the previously verified local
distribution. Its EXE SHA-256 is
`80c7c18ce904beff656247cbc2438a991015d708712cdc7449cd05a52c41c1f2`.
The older installed Qt EXE returned `supported=false` for progressive discovery;
the replacement exposes the Windows named-pipe progressive API. No player
download, source rebuild or internet access on Windows was required.

The targeted installer helper replaced/added 14 runtime files. It excluded
QA test EXEs, integration diagnostics and private settings from its input.
All 54 non-runtime/preserved files, including `FoxicMPQt.ini` and `qt.conf`,
retain their original hashes. Backup and per-file old/new hashes are at
`%LOCALAPPDATA%\YTD-FoxicMP-QA\20261122\installed-qt-backup-20261122`.
The user INI remains
`382f4cdfa803dbc42a221f96991bfc0623a3bf8960230db9083746e0db4ddc1e`.

An additional app-relative NTFS junction `FoxicMPq` links the installed
Harvester directory to that existing Qt installation. The Classic `FoxicMP`
junction remains independent and unchanged. Existing edition preferences were
not rewritten; automatic lookup can now find Qt first, and explicit Classic
selection still resolves Classic. The Harvester EXE itself remains
`456f69b7456f53e675c44d78753e1698e1a65a7b567314a21a6108823f4b642e`.

The installed-EXE acceptance harness now supports either edition. Qt connects
to the actual broker's private per-session profile, not the player's unrelated
default endpoint. It neither prelaunches the player nor synthesizes status.
`installed-harvester-qt-01` passed, with GUI and backend exit codes 0:

- Actual installed Harvester download and cover Play buttons launched Qt.
- No source GUI import or exact-player environment override was used.
- The player window became visible without external show/move assistance.
- SRT was visibly rendered over moving H.264/AAC at about 1.2 seconds.
- Both initial Play and reopen had incomplete originals: video
  1,179,648/2,507,116 bytes; audio 196,608/490,887 bytes.
- Two chapters, normal close/reopen, buffer exhaustion/resume and explicit
  native `filesClosed` all passed.
- The final MP4 has chapters, subtitle and attached cover; archive registration
  occurred once, the queue emptied and each original media source had one GET.
- Original A/V hashes match the fixture inputs after completion.

This is generated loopback HTTP acceptance with `--load-info-json`, not an
online YouTube/VK/Rutube extraction test. The test-only 120-second socket
timeout permits deliberately held tails; normal defaults were not changed.
Qt playback uses the integration's private profile, so test history does not
enter the standalone user profile.

Final audit: all 54 preserved Qt files, 16 protected Classic/Harvester files and
158 captured shell registry keys are unchanged. Both player links resolve to
the intended separate installations. The one-shot Qt acceptance task was
removed and owned Qt/Harvester processes stopped. Focused Linux regression:
43 tests, 39 passed and 4 Windows-only skips. Actual Windows evidence is the
successful native installed-EXE run above.

Artifacts: `dist/qa/harvester-qt-windows-20261122/report.json`,
`acceptance.json`, `qt-subtitles.png`, and `harvester-ready.png` in that folder.
No release was published and no Classic, Harvester EXE or Android APK was
replaced during this Qt installation task.

## Expanded Installed Format Matrix

The expanded check used the same installed Harvester EXE and both installed
player distributions above, through ordinary download and cover Play clicks.
There were 24 unique scenarios (12 formats per edition) and 26 executions,
including a corrected Vorbis-fixture repeat and a Classic hidden-window repeat.
Fourteen scenarios passed end to end, seven per edition. Nineteen had a visible,
moving preview. These results supersede any inference of broad compatibility
from the earlier, narrower acceptance checks; they do not invalidate the
successful separate H.264/AAC workflow.

Fixtures were generated SDR 320x180/25fps, 30-second files, with two chapters,
English VTT converted to SRT, and a cover. Media HTTP was loopback-only;
metadata used `--load-info-json`. No internet access was needed on Windows.
This is not online extractor acceptance, a firewall/network-isolation audit,
HDR/4K qualification, or a physical speaker-output test.

| Input | Qt | Classic |
| --- | --- | --- |
| Separate H.264/AAC, MP4 + M4A | Full pass | Full pass |
| Separate VP9/Opus, WebM + WebM | Full pass | Full pass |
| Separate AV1/Opus, MP4 + WebM | Full pass | Full pass |
| Separate HEVC/AAC, MP4 + M4A | Full pass | Full pass |
| Separate H.264/Opus, MP4 + WebM | Full pass | Full pass |
| Separate VP9/AAC, WebM + M4A | Full pass | Full pass |
| Separate AV1/AAC, MP4 + M4A | Full pass | Full pass |
| Separate VP8/Vorbis, WebM + WebM | Preview/SRT pass; final mux fails | Preview/SRT pass; final mux fails |
| Combined H.264/AAC, faststart MP4 | Preview pass; duplicate final output | Decoder runs; player window hidden |
| Combined VP9/Opus, WebM | Preview starts; reader/finalization fail | Decoder runs; player window hidden |
| Combined AV1/Opus, fragmented MP4 | Playback does not start | Playback does not start |
| Combined HEVC/AAC, fragmented MP4 | Preview starts; reader fails after resume, duplicate output | Decoder runs; player window hidden |

"Full pass" includes live SRT, two applied chapters, incomplete-source playback,
normal close/reopen, buffer exhaustion/resume, unchanged completed source hashes,
one original HTTP GET per resource, final chapters/subtitle/attached cover,
exactly-once archive registration, and explicit native `filesClosed`.
Combined profiles retain the existing no-live-SRT limitation; a final embedded
subtitle is not evidence of subtitles during their download.

### Failures and Follow-Up Boundaries

1. Harvester's `downloaded_files_from_lines` accepts the internal progressive
   `source.mp4` from a download destination log as a completed user video.
   The combined Qt H.264 and HEVC outputs contain both the titled movie and
   `source [audio-track] [subs-en].mp4`; H.264 reports two new files for one
   queue item. Moving this internal source can also endanger an active reader,
   but that is not yet a proven explanation for every reader failure.
   Exclude session internals and test that only the intended final output is
   processed, while preserving the source until reader release.
2. The base downloader forces MP4 merging. Both players preview VP8/Vorbis
   with SRT, but finalization fails. A direct check using the installed Windows
   FFmpeg confirms `Could not find tag for codec vp8` / `codec not currently
   supported in container` for MP4 stream copy. Choose a compatible final
   container rather than treating this as a player decoder failure.
3. Combined WebM also reaches an unsupported thumbnail-embedding operation:
   `Supported filetypes for thumbnail embedding are: mp3, mkv/mka, ogg/opus/flac,
   m4a/mp4/m4v/mov`. Final-container and cover/subtitle policies must agree.
4. Classic reports playing and advancing decoder I/O for combined H.264, VP9
   and HEVC, but its actual window remains `visible=false`. The H.264 case was
   repeated and failed the same way. No external show/move command was used to
   turn it into a pass. The earlier packaged show-mode fix is insufficient for
   these combined cases.
5. Combined AV1/Opus never reaches active playback in either edition, despite
   the advertised profile. The generic timeout/unavailable result does not
   establish the exact player/adapter root cause. Separate AV1/Opus passes.

The first Qt Vorbis attempt had a very small low-bitrate audio fixture: its
withheld prefix was below the 64-KiB publication block. This was not counted
as a decoder incompatibility. A deterministic higher-bitrate Vorbis fixture
was used for Classic and a Qt recheck; both visibly played with SRT before
the final-container failure. The original fixture/manifest and failed attempt
remain recorded, and the canonical 24-case report uses the corrected Qt run.

### Evidence and Preservation

Local evidence root: `dist/qa/harvester-formats-windows-20261122/`.
`format-matrix-report-20261122.json` contains canonical results, rechecks,
fixture hashes, process evidence, final status, errors and safety checks.
`format-matrix-evidence-20261122.zip` contains 635 JSON/log/screenshot entries,
including the installed FFmpeg diagnostic, but excludes personal backup files.
The ZIP integrity check passed. Its extracted contents are under `evidence/`.

Representative rendered-caption screenshots:

- `evidence/installed-format-matrix-01/classic/hevc-aac/classic-subtitles.png`
- `evidence/installed-format-matrix-01/qt/av1-opus/qt-subtitles.png`
- `evidence/installed-format-vorbis-recheck-01/qt/vp8-vorbis/qt-subtitles.png`

Final audit matched all 19 protected file hashes and all 158 captured HKCU
registration keys. QA-only Classic history/placement changes were restored;
existing user records and preferences were preserved. Installed binaries were
unchanged. Owned test processes stopped and the one-shot
`YTD-Harvester-Format-Matrix-20261122` task was removed.

Only acceptance tools/tests were added or extended for this check; the listed
production defects were not silently patched or installed. Focused Linux
regression ran 24 tests: 20 passed and four Windows-only tests were skipped.
Actual Windows acceptance is the 26 executions reported above, not those skips.

## Expanded Matrix Corrections, 2026-11-23

The installed Harvester was rebuilt offline and updated in place. Qt's installed
runtime was not changed. Classic received a focused native window-activation
fix, retaining its existing DLL distribution and personal profile.

### Harvester Changes

- Only completed top-level MP4/MKV outputs enter the final-file pipeline.
  Progressive originals and derived files under session roots stay pinned.
  The former extra `source.mp4` result is no longer treated as a second movie.
- yt-dlp may choose MKV when the selected codecs do not fit MP4; combined WebM
  is remuxed to MKV before subtitle/cover embedding. This is stream copy, not
  an automatic quality-reducing video transcode. Final-file recognition,
  archive naming and the GUI timestamp fallback also recognize MKV.
- With an exact advertised separate-fMP4 codec profile, one combined HTTP
  source supplies two local stream-copy preview outputs. The network format
  selection is unchanged and the media URL is not downloaded a second time.
  These preview outputs can carry the same complete SRT resource as separate
  original inputs. Older shared-resource paths remain capability-gated.
- Opus normalization restores the declared pre-skip edit when a stream-copy
  muxer has reset the initial timestamp to zero, and corrects a bounded
  half-millisecond WebM-origin rounding error that can survive an MP4 remux.
  Arbitrary other timestamp edits are not silently rewritten. Packet payload
  hashes and append-only published prefixes are covered by regression tests.

### Classic Activation

An API response reporting `playing` did not prove that Classic's window was
visible. Diagnostic status confirmed `activate=true` and successful immediate
showing, followed by loss of visibility during the asynchronous opening path.
Simply restoring/showing the frame at the previous point, or moving initial
API publication later, did not establish a reliable fix.

The clean implementation shows the frame before creating the graph and stores
a weak reference to the exact accepted source for one activation after
`OnFilePostOpenMedia` finishes. Cancelled/replaced sources cannot activate a
different graph. `activate=false` does not request either activation. Status
also exposes a read-only `windowVisible` value. There is no repeated window
forcing from the test harness or an unbounded activation timer.

Classic source changes are in
`/media/sf_Studio/Programs/MPMY-src/src/apps/mplayerc/ClassicProgressiveApi.cpp`,
its header, and the post-open callback in `MainFrm.cpp`. Diagnostic hooks and
trace-only API fields were removed from the installed acceptance build.
The earlier failed and diagnostic runs remain separate from final acceptance.

### Intermediate Installed Builds

- Harvester EXE: `994474df397f6da6c8f860ce7a06bd3dcb520fe0e6b796b6b7226a2297cdb324`.
- Classic EXE: `f151d02a4821f266cc5559b1251163cdebe67e5e1f3bb4aa00771fb7aec704f2`.
- Qt EXE, unchanged: `80c7c18ce904beff656247cbc2438a991015d708712cdc7449cd05a52c41c1f2`.
- Harvester installer: `7e99a68880740ad90ad84ce67eb52da61bb230a7436fbabe328ff555c0ed3701`.

Original settings and executables have private rollback copies under
`%LOCALAPPDATA%\YTD-FoxicMP-QA\20261122`. No release was published.
Final acceptance and preservation results are recorded below after the runs.

### Qt Native Visibility Guard

The first final Qt matrix (`installed-format-fixed-10`) passed 11 of 12 cases.
In VP9/AAC, the native API reported playback with loaded subtitles but the main
HWND remained hidden. The unchanged binaries passed the complete targeted
recheck (`installed-format-fixed-11`), including reopening. That successful
retry alone is not evidence of a fix for the intermittent window failure.

Harvester now arms a one-shot Windows visibility check only after an explicit
activating Qt start. It waits for the matching session/generation to begin
playing (or pause), then checks the native Qt main window belonging to the
still-live process launched by that client. Only an actually hidden HWND is
shown asynchronously. Existing visible windows, unrelated/reused processes,
Classic, Linux, non-activating starts and stopped/expired requests are not
changed. The operation neither repeats indefinitely nor forces foreground
focus, and a display error cannot invalidate an accepted media reader lease.
The Qt executable and its personal profile remain unchanged.

The deterministic native-window test must run on an interactive window
station. An SSH service window station cannot demonstrate window visibility;
the ordinary SSH regression explicitly skips this one GUI check. The separate
interactive regression (`native-window-regression-02`) passed. Earlier failed
SSH visibility attempts are retained as diagnostics, not counted as passes.

The installed acceptance tool also has an optional `--hide-player-once`
fault-injection case. It hides the main Qt HWND after playback begins and
requires the installed Harvester to restore visibility. Normal format runs
never show the player window from the test harness.

`installed-format-fixed-12` passed that injected VP9/AAC scenario: the native
window was hidden at position 0.2 seconds, recovered by the installed broker,
then closed and reopened with rendered subtitles while the download was still
incomplete. Buffer exhaustion/resumption, final chapters/subtitle/cover,
archive-once semantics, original bytes, protected files and captured registry
entries also passed. This is an additional regression, not a thirteenth codec
combination.

The updated Harvester build is `harvester-formats-fixed-build-04`:

- Installed EXE SHA256: `903706c829e96d8d5f6e19f399e7b65fb558cbeac9a862937afdc959803a17f7`.
- Installer SHA256: `fb9d2cbe81da9e378a71cb4c8ba6a6fe51c0818134f75023917f17b95838063a`.
- Build, installer build and installation exit codes: all zero.
- Windows focused regression: 36 executed, 35 passed, one interactive-only
  skip; the separately scheduled native-window GUI regression passed.
- Linux focused regression: 74 executed, 66 passed, eight environment/platform
  skips. These skips are not substitutes for Windows acceptance.
- The previous Harvester EXE and every changed installed payload file have
  private rollback copies under `harvester-formats-fixed-build-04/runtime-before-update`.
  All 18 protected files other than the deliberately replaced Harvester EXE
  and all 158 captured registry keys matched before/after installation.

The full post-update matrix uses `installed-format-fixed-13`; its final result
is recorded after completion below.

### First Post-Update Classic Result And Initially Deferred Rechecks

`installed-format-fixed-13` completed against the installed Harvester
`903706c8...` and clean Classic `f151d02a...`. At that stage nine of twelve
Classic cases passed all gates. The later run below supersedes the pending
recheck status; these original observations remain part of the history.

| Classic case | Result |
| --- | --- |
| H.264/AAC, VP9/Opus, AV1/Opus, HEVC/AAC | PASS |
| H.264/Opus, AV1/AAC | PASS |
| Combined H.264/AAC, VP9/Opus, AV1/Opus | PASS |
| VP9/AAC | Initial API reader was not confirmed; recheck pending |
| VP8/Vorbis | Initial API reader was not confirmed; recheck pending |
| Combined HEVC/AAC | API showed paused with loaded A/V and SRT, no decoder error; recheck pending |

For each passing case, the check includes the actual installed GUI/helpers,
incomplete originals at both Play clicks, visible captions, close/reopen,
buffer exhaustion/resume, two final chapters, embedded subtitle and cover,
exactly one archive entry, unchanged original bytes and explicit filesClosed.
The older `installed-format-fixed-09` Classic 12/12 result used the preceding
Harvester EXE and is retained as history, not substituted for this result.

The user reported possibly pressing Space while working in another program.
That could explain a paused observation, but does not prove the cause of the
two missing initial readers. No matching FoxicMP application error was found
in the inspected Windows WER interval. No failed case was automatically
resumed, silently rerun to PASS, or labelled an unsupported codec.

The proposed Classic-only recheck was guarded by an interactive-session idle
check: input had occurred 1.187 seconds earlier, below the required 60 seconds.
It exited with code 3 without creating a test work directory or launching a
player. The user then explicitly deferred the three rechecks. They remain
pending; no further GUI tests were run. The inactive one-shot task was removed,
and no Harvester/Classic/Qt test processes were left running.

Final preservation audit matched all 19 protected current file hashes, all
16 original settings/history files and all 158 captured HKCU entries. Installed
EXE hashes matched their receipts. The Windows Qt binary remains unchanged.

The updated QA entry points default to Classic and reject Windows Qt before
creating work directories. Four Windows policy tests passed without starting
a player. The application itself was not rebuilt merely to change the QA
scope, and the user's persisted edition preference was not overwritten.

Current artifacts in
`dist/qa/harvester-formats-fixed-windows-20261123/`:

- `format-matrix-classic-report-20261123.json`: incomplete acceptance, exact
  results, pending cases, preserved files/registry, installed/source hashes.
- `format-matrix-classic-evidence-20261123.zip`: 590 generated JSON/log/image
  entries, including pre-scope-change Qt history; no personal backup files.
  SHA256 `d023e95c89ec5164f7786511c3dc20cd6d81c78fed504036d65fc92fe2095058`.
- `fixed-source-04.tar.gz`: exact Harvester build inputs before the subsequent
  Classic-only QA policy; SHA256
  `5592ec4ca6bc4f44be17c84dbe707a075e73e5eef818ae5551bd65c84b8b4a92`.

These are offline 30-second SDR fixtures, not online extractor, 4K/HDR,
two-hour soak, physical sound/A-V-sync or universal-format acceptance.
No release was published.

### Successful Classic-Only Recheck

After the user explicitly confirmed that Windows was free, only VP9/AAC,
VP8/Vorbis and combined HEVC/AAC were repeated through the installed Harvester
and Classic. Run `installed-format-fixed-15-classic` completed with exit 0:

| Case | Result | Elapsed |
| --- | --- | --- |
| VP9/AAC | PASS | 48.83 s |
| VP8/Vorbis | PASS | 49.55 s |
| Combined HEVC/AAC | PASS | 48.36 s |

All three checked incomplete playback, visible SRT, two chapters, a visible
window on both Play clicks, close/reopen, buffering/resumption, the completed
file's embedded subtitle and cover, exactly-once archive, unchanged original
bytes and explicit filesClosed. QA runner, downloader and Harvester GUI exit
codes were zero; Classic windows closed. A separate Classic process exit-code
assertion is not part of this harness.
No manual forced Play, window showing or subtitle bypass was applied.

Installed Harvester `903706c8...` and Classic `f151d02a...` are unchanged from
run 13, as are all 19 protected current files. The audit again matched all
16 original settings/history files and 158 captured HKCU entries. Windows Qt
was not launched. Test applications were closed and the temporary
`YTD-Classic-Recheck-20261123-15` task was removed.

The combined bounded result is **12/12 distinct Classic combinations**:
nine accepted results from run 13 plus these three successful rechecks.
It is not a claim of one clean 12-case run; earlier failures are retained,
and their exact cause is not established by a successful repeat. No application
code, installed binaries, user preferences or file associations were changed
for this recheck. The full FX/AT matrix, online extractors and physical A/V
acceptance remain separate.

New local artifacts under the same QA directory:

- `format-matrix-classic-recheck-20261123.json`: all 12 accepted combinations,
  their individual source runs, the three initial failed observations,
  preservation audit and the explicit full-conformance limitation.
- `format-matrix-classic-recheck-evidence-20261123.zip`: 77 generated
  JSON/log/screenshot entries, only the Classic recheck, with personal backups
  excluded. SHA256
  `18a50c21e3ece467ff490e6df806b7d4fe4924682ce85ad6e2944c31bbbbb7f3`.
