# Controlled Runtime Payloads

## Unpublished Update Candidate

`candidates/20261203/` isolates FFmpeg 9.1, PyCryptodomex 3.24.2 and Mutagen
1.48.1 from the published runtime pins below. The FFmpeg source archive was
verified with the official release signing fingerprint
`FCF986EA15E6E293A5644F10B4322F04D67658D8`; all candidate downloads are SHA-256
pinned. Python remains 3.12.11, with the `Cryptodome` namespace retained.

Dispatch `android-runtime.yml` with `architecture=all`, `component=runtime`,
`recipe_set=candidate-20261203` on the candidate branch. This source-builds
Python, FFmpeg, certificates and PyCryptodomex in each architecture job.
Mutagen's complete source archive is retained and validated for payload assembly.
The unchanged `termux-am` helper is built first so Maven failures are detected
before compiling the native dependency graph. Its candidate-only retry helper
keeps Gradle's downloaded dependencies, limits workers to two, and makes at most
three attempts only for explicit HTTP 429 resolution failures, with 120/300-second
backoff. Compiler failures are never retried. The WebRTC Audio Processing 1.3
archive uses Debian's byte-identical copy after freedesktop.org returned HTTP 503;
the original recipe hash remains mandatory and is checked before Docker setup.
Preflight checks all four recipes and applies the FFmpeg source patches without
fuzz before installing the Docker build tools. Existing ABI flags, codec options,
minimum API 26 and 16 KB linker flags remain in effect.

Candidate assembly must explicitly pass `--native-locks
android/native/candidates/20261203` and use newly pinned build manifests. Default
assembly still uses the published runtime. Successful compilation alone does not
approve the payloads: ELF/dependency/alignment checks, Android execution tests,
FFmpeg processing, metadata/crypto checks and fresh source review remain required.
The user requested build and compatibility checks only, not publication.

Before unpacking downloaded candidate packages, run
`scripts/verify_controlled_build.py` with explicit `--folder`, `--architecture`,
`--commit` (the native-producing commit, not a later test-only commit),
`--native-locks native/candidates/20261203`, `--recipe-set candidate-20261203`
and `--report`. It checks the complete build inventory, including raw package
hashes directly inside `runtime-packages.tar.gz`, selected locks, recipe patch,
Mutagen source and target completion records. It does not extract source trees
or approve Android execution or corresponding-source completeness.
Extract the verified raw packages onto a Linux filesystem: Debian epoch colons
in package filenames cannot be represented on a Windows shared filesystem.
Large source archives can remain on the shared disk.

The opt-in instrumentation test `NativeRuntimeCandidateTest` runs the offline
probe in the APK's own Python/FFmpeg environment and private cache directory.
It checks exact module/tool versions, native AES-CBC/GCM and ARC4 vectors,
SHA-256, H.264/AAC MP4 processing, attached cover/chapters/subtitles, Mutagen
MP4/ID3 tag roundtrips, local HLS, VP9/Opus WebM and AV1/AAC / HEVC/AAC MP4
processing and decoding. Its fixture
annotation excludes it from regular published-runtime tests. After assembling
and integrating the candidate into an isolated QA APK, explicitly select:

```sh
./gradlew connectedDebugAndroidTest \
  -Pandroid.testInstrumentationRunnerArguments.class=com.liberivixer.youtubeharvester.NativeRuntimeCandidateTest \
  -Pandroid.testInstrumentationRunnerArguments.native.ffmpeg.version=9.1 \
  -Pandroid.testInstrumentationRunnerArguments.native.mutagen.version=1.48.1 \
  -Pandroid.testInstrumentationRunnerArguments.native.crypto.version=3.24.2
```

Do not pass the normal `notAnnotation` exclusion for this opt-in run. The same
Python asset can validate the probe on a Linux host, but that is not evidence
that the Android ABI binaries execute. The host report records this distinction.

The Gradle build retains the upstream 0.18.1 wrapper classes but replaces every
native entry of the library and FFmpeg AARs. No upstream Python/FFmpeg payload
is retained. `controlled-artifacts.json` pins the producing build inventories;
`controlled-payloads.properties` pins the resulting replacement bundle.

With the downloaded and verified core/extension artifacts retained in their
recorded `android/build` locations, run from the repository root:

```sh
python3 android/scripts/package_controlled_payloads.py --android android \
  --inputs android/native/controlled-artifacts.json \
  --ndk /path/to/android-sdk/ndk/28.2.13676358 \
  --output android/build/controlled-payloads-20261005-r2/runtime-replacements.zip
```

The output directory must not already contain the target ZIP. Payload assembly
checks package hashes, ELF architecture, non-system dependency closure and
64-bit 16 KB alignment. It includes Cryptodome 3.23.0 and Mutagen 1.47.0 and
records each packaged file's producing package and hash in the adjacent JSON.
All payload symlinks are relative and remain inside `usr/`.

Use Android's platform `libmediandk.so`, not Termux's same-named compatibility
shim. Bundling the shim shadows the system library and breaks the system native
dependency graph. Assembly checks every imported shim symbol against the pinned
NDK's API 26 platform stub for each ABI before excluding it from the payload.
This does not substitute for API 26 device acceptance.

For a fresh checkout with GitHub access, restore the pinned prepared bundle:

```sh
python3 android/scripts/fetch_controlled_payloads.py --android android
```

Until publication it is a draft-release asset and requires authenticated read
access. CI uses its read-only GitHub token. A missing asset or mismatched hash
stops the build; no old runtime fallback is used. Existing local bundle files
are checked and never silently replaced.

Downloading the recorded artifacts and unpacking their
`runtime-packages.tar.gz` reuses compiled intermediates; it is NOT a source
rebuild. For actual compilation, use the pinned Termux recipes and
`scripts/build_controlled_runtime.sh`, then rebuild the launchers/QuickJS and
review the new package inventories before assembling. See
[source rebuild procedures](../legal/SOURCE-REBUILD.md). Rebuilt bytes must not
be silently accepted under the old artifact hashes. Existing accepted signed
APKs can be packaged without rebuilding or resigning them.

## Previous WebP Repair

Earlier candidates changed the upstream `ffmpeg:0.18.1` AAR only for five WebP libraries per ABI.
`scripts/patch_ffmpeg.py` replaces those ELF payloads during the Gradle build;
the upstream AAR remains covered by Gradle dependency verification.

- Source: official libwebp 1.6.0, included as `libwebp-1.6.0.tar.gz`.
- Source URL: https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.6.0.tar.gz
- Source SHA-256: `e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564`.
- Android NDK: `28.2.13676358`, minimum API 26, Release, shared libraries.
- Linker: `-Wl,-z,max-page-size=16384`.
- Bundle SHA-256: `cc5adfc8ac62b4213f044c931f55d4275a4c3f69e24240a19ef8a93c7a477162`.

Rebuild with `python3 scripts/rebuild_webp.py --ndk /path/to/ndk/28.2.13676358`.
Review outputs and update the pinned bundle hash when rebuilding. The source is
unmodified. The bundle includes upstream COPYING, PATENTS and AUTHORS; include
the source archive and rebuild script in the corresponding release sources.
This does not replace source obligations for the rest of FFmpeg and its codecs.
