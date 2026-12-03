# FoxicMP Client

Compatibility target for Harvester 1.2.2: FoxicMP **0.2.3**, SDK **1.115**,
upstream commit `267f7ac911d3722b07bfeaaa66f21317d68f7b35`.
The December handoff's schema-2 client was compared with this adapter; local
relative imports, Windows transport retries and profile isolation are retained.
The provenance below describes the original import, not a byte-identical copy
of every file in the newer SDK. Release binaries are pinned separately in
`packaging/foxicmp-lock.json`. Linux uses Qt; Windows release acceptance uses
Classic only. Historical Windows Qt reports are not current acceptance.

Imported from `Import/FoxicMP-Harvester-Linux-integration-2026-11-21.zip`.
Archive SHA256: `a4bc96b6937f35dbb3fdf4b9b87992a3c5b64598ef92bd81b130fb5be6432248`.

Upstream commit: `6a6478b661bbcb14265288130ec53212efbd1012`, with local
upstream modifications (`sourceDirty: true`). `UPSTREAM.json` records the
original hashes; package-local import statements have been adjusted here.
License: GPL-3.0, see `LICENSE.txt`.

Windows named-pipe transport was imported separately from
`qt/tools/progressive_windows.py` in the local FoxicMP source checkout.
Its SHA-256 is `fa48010d85e771dd40d05d58df6858def65bef72ead8027ef30f7033e768cde2`.
That hash identifies the original transport; the local module also contains
PID-scoped Qt/Classic window visibility helpers and is no longer byte-identical.
The client uses a package-relative transport import.
Harvester supplies its own Windows fixed-drive/ACL checks and edition selection.
The client also removes inherited Qt plugin paths and retries only read-only
pipe queries after a disconnect, never an ambiguously delivered mutation.

Windows acceptance and the current Classic live-SRT limitation are recorded in
`docs/foxicmp-windows-integration-20261122.md` in the repository root.
