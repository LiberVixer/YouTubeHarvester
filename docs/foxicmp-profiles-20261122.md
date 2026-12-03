# FoxicMP: API Profiles And Growing Files, 2026-11-22

## Implemented Scope

This extends the existing Linux Qt integration. It does not enable a new
Windows or Android preview implementation or rebuild the player.

1. Harvester queries the installed player's `--progressive-api-info`, caches
   capabilities by executable path/size/mtime, and selects only an advertised
   schema-2 playback profile with SHA-256 integrity and reader leases.
2. Separate direct HTTP(S) tracks are selected by actual codec/container:
   H.264, HEVC, AV1, VP9 or VP8 video; AAC-LC, Opus or Vorbis audio, only when
   the exact pair is advertised. MP4/fMP4, WebM and mixed pairs are considered.
   This is a capability gate, not a promise that every codec configuration or
   arbitrary file will pass the player's bounded native parser.
3. Combined files use one physical HTTP download and two logical media views.
   MP4 without extractor codec metadata, as returned by VK, is inspected locally;
   codecs are not guessed. Unsupported actual configurations fail closed for
   preview while the ordinary download continues.

The chosen yt-dlp formats, quality, original URLs, headers and proxy are retained.
The number of concurrent HTTP writers follows physical resources, not logical
track count. The configured aggregate rate limit is split across those writers.

HLS/DASH fragment sequences, live streams, DRM, external downloaders and
multi-audio selection remain outside this new direct-file route. Existing
legacy routes are unchanged. No claim is made of universal format support.

## Local Stream-Copy Preparation

Real YouTube WebM headers can be rejected by the installed native WebM parser.
When an equivalent fMP4 profile is explicitly advertised, Harvester stream-copies
confirmed local WebM bytes into a private fragmented-MP4 playback resource.
Mixed pairs normalize only their WebM side. Combined MP4 uses a local fMP4
playback copy when the corresponding profile is advertised; this also avoids
the player's 1 MiB ordinary-MP4 index limit found on the VK sample.

FFmpeg receives local bytes through stdin, with `file,pipe` protocols only,
`-c copy`, and no network addresses or credentials. It publishes only complete
headers and closed `moof`/`mdat` pairs. Published bytes are append-only; the
derived total length is null until successful EOF. Original files are retained
unchanged and feed the normal final postprocessors. A combined final file uses
a local copy so postprocessing cannot rewrite an actively published original.
There is no second media HTTP request.

For separate WebM Opus, the first packet timestamp is compared to the real codec
pre-skip. A rounding discrepancy of at most 0.501 ms is restored to the exact
48 kHz pre-skip using FFmpeg's output timestamp offset. Larger shifts disable
this optional preview path rather than inventing synchronization. Compressed
audio packets remain unchanged. No binary-header patching or transcoding is used.

Stream-copy workers are asynchronous and do not block HTTP writers on a slow
player. Their failure disables preview only. Playback copies use additional
temporary disk space, potentially roughly the size of the normalized inputs;
originals and files belonging to uncertain readers are not removed automatically.
Tail-indexed MP4 may still need the index before any preview is possible.

## Metadata And Sidecars

Title and chapters remain available before playback. Selected subtitles on
separate-track paths retain the existing VTT-to-SRT conversion and default-track
behavior. Cover images remain in Harvester's thumbnail and final postprocessing.

The current SDK/native combined-file path requires exactly two tracks and one
resource. Consequently this path does not publish separate subtitle or cover
resources to FoxicMP. Their ordinary downloading/final embedding is not removed.
This is a known player limitation, not complete combined-file subtitle support.

The loading ring/Play overlay and explicit-click startup remain unchanged. The
native player probes actual confirmed bytes before starting a reader. Unsupported
media never forces a lower quality or fails the final download.

## Actual Service Acceptance

Tests used the installed Linux Qt player in isolated muted offscreen profiles,
managed yt-dlp 2026.10.26, fresh extractor metadata and actual service/CDN HTTP
downloads through the user's existing local proxy. They did not alter the user's
queue, main archive or player preferences.

| Service | Original formats | Playback preparation | Verified result |
| --- | --- | --- | --- |
| YouTube `aircAruvnKk` | 302 VP9/WebM + 251-8 Opus/WebM | Both stream-copied to fMP4 | Playing 3.00 to 15.15 s; 12 chapters; English SRT loaded |
| YouTube `aircAruvnKk` | 398 AV1/MP4 + 251-8 Opus/WebM | Opus side stream-copied to fMP4 | Playing 3.17 to 15.40 s; 12 chapters; English SRT loaded |
| YouTube `aircAruvnKk` | 298 H.264/MP4 + 140-8 AAC/M4A | Original separate fMP4 | Playing 3.18 to 15.35 s; 12 chapters |
| VK `video-18403220_456239696` | `url240`, H.264/AAC in one MP4; codecs absent from extractor data | Inspected locally, stream-copied to shared fMP4 | Playing 3.08 to 15.28 s; 21 chapters |

Every physical original was still incomplete at playback start. Native probes
accepted all four cases, decoder I/O was nonzero for audio and video, and playback
advanced at least 12 seconds. Tests deliberately cancelled their own downloads
after that interval and verified explicit reader release. They are progressive
acceptance tests, not full downloads of the service videos. One H.264 attempt
received CDN HTTP 403; repeating extraction with fresh URLs passed without an
integration change. Early WebM/MP4 parser failures motivated the preparation above.

Portable sanitized evidence is under `dist/qa/foxicmp-profiles-20261122/`.
Private source metadata and temporary signed URLs are not included there.

## Automated Checks

- Unit cases cover exact capability matching, unsupported scopes, mixed tracks,
  shared resources, codec inspection and nondecreasing confirmed prefixes.
- Real FFmpeg tests compare every compressed packet hash before/after stream-copy
  and verify that previously published bytes do not change at EOF.
- Local HTTP tests check one GET per original source, unchanged final packets,
  archive registration after success, and successful download despite a remux failure.
- Installed-player fixture tests cover partial playback, unknown-to-known derived
  lengths, append completion, natural EOF and explicit reader release for both
  VP9/Opus and combined H.264/AAC.
- The full desktop discovery exposed ten pre-existing language subtest failures
  in `test_readme_current_docs`: expected README tokens/layout no longer match the
  current documents. Those unrelated documents/tests were not changed here.

Final results: 61 focused tests passed; both installed-player completion tests
passed. Desktop discovery with only the unrelated README token/layout test case
excluded ran 206 tests: 200 passed and six opt-in/platform tests were skipped.
Ruff passed for the new integration modules/tests, shell syntax checks passed,
and `git diff --check` reported no whitespace errors. The tested Linux player
SHA-256 was `c1d48638c01479114470ee6b5644ac5ed7811b0db36d338a6eb02e3653a752e4`;
the player binary and its sources were not changed in this task.

Reproduce the new local checks:

```bash
.venv/bin/python -m unittest tests.test_foxicmp_profiles tests.test_foxicmp_remux tests.test_foxicmp_profiles_http
YTD_FOXICMP_ACCEPTANCE=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_foxicmp_profiles_player
```

For actual service acceptance, use the explicit runner
`tests/run_foxicmp_real_profiles.py URL --formats SELECTOR --work NEW_PRIVATE_DIRECTORY`.
It is never executed by ordinary test discovery. Native feature advertisement,
fixture tests and these four recordings do not establish compatibility with all
HEVC/VP8/Vorbis sources, all service videos or Windows player editions.
