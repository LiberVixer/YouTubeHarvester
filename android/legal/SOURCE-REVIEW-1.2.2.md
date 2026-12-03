# Android 1.2.2 Source-Coverage Delta

Engineering decision, 2026-12-03. The exact four signed APK hashes and scope
are recorded in `SOURCE-REVIEW-1.2.2.json`. This decision does not change the
historical preparation reports or turn their hash checks into source audits.

## Retained Inputs

The shared source archive is byte-identical to the completed 1.2.1 source set
(`c6b90687e95251082a1a261053aa4ba2bfcb302edd2099261c45868877cf907f`).
The 132 resolved producer artifacts, including both controlled local AARs,
have identical identities and binary SHA256 values. Native/build locks and
Gradle verification metadata are unchanged. All six controlled payloads per
ABI were compared to each exact new signed APK: 24 matching entries.

Consequently, the substantive producer/build-input, NDK/LLVM, Rust, Maven,
AndroidX and original-notice closure recorded in `SOURCE-REVIEW-1.2.1.json`
continues to cover these unchanged inputs. It was not inferred from generic
license templates or from a new download checksum alone.

## Changed Inputs

The current application archive contains the complete Android application and
build scripts, including the skip controls and updated extractor integration.
The compilation input commit is `50a02fab17119d999808b760aaf840f8be464163`.
The corrected application explicitly requests both legacy storage permissions
through API 28 and checks both before publishing to Downloads. Two focused
regression tests cover legacy and modern Android versions. The signed candidates
were matched to the frozen unsigned build inputs; both permissions were also
checked in each packaged manifest, not inferred from source declarations alone.
Release-only documentation added afterwards does not change those APK bytes.

The original yt-dlp 2026.11.23 preferred source tar is retained in
`android/native/yt-dlp-2026.11.23.tar.gz`; its upstream URL and SHA256 are in
`yt-dlp-source-lock.json`. The validator compared all 1041 preferred Python
files, including the ZIP entry point, byte for byte. Six EJS auxiliary files
are unchanged from the previously reviewed distribution. Their preferred
inputs, npm archives and notices remain in the shared source set.

The new application archive supersedes historical application and yt-dlp
snapshots inside the shared archive. Those old appendices are preserved as
history, not presented as the source for the new extractor.

## Exact Artifact Checks

Each signed APK passed certificate, manifest/version/ABI, ZIP and applicable
64-bit ELF alignment checks. Its raw yt-dlp resource matches the reviewed
distribution. The approved permanent signing identity is unchanged. The
packager checks the exact APK/source hashes and binds the final release
commit; it must not substitute a rebuilt or newly signed candidate silently.

Local evidence: `android/build/release-1.2.2-source-review/` contains the
resolved dependency graph comparison and `SOURCE-DELTA-FIXED-R2-VERIFIED.json`.
The public machine-readable decision preserves the conclusions and hashes.

Corrected-build CI passed 151 JVM tests and 36 API 26 / 38 API 35 debug emulator
tests. Three external-fixture tests were explicitly excluded. Emulator evidence
does not replace acceptance of these exact signed APKs on physical devices.

No fresh physical ARM/16-KB or LDPlayer 1.2.2 acceptance is claimed. Whole
upstream byte-reproducible/offline rebuilding and patent/legal warranties are
outside this engineering decision. Original notices accompany distribution.
