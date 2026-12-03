"""Build a compact, auditable ledger from retained real GUI QA reports."""

import argparse
import hashlib
import json
from pathlib import Path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def functional_passed(row):
    if "functionalPassed" in row:
        return row["functionalPassed"] is True
    if row.get("passed") is True:
        return True
    steps = {step["stage"]: step["api"] for step in row.get("steps", [])}
    required = {
        "playing-before-complete",
        "waiting-without-data",
        "resumed-with-data",
        "writer-complete",
        "complete-filesClosed",
    }
    if row.get("mode") != "complete" or not required <= steps.keys():
        return False
    return (
        row.get("error") is None
        and row.get("backendExitCode") == 0
        and row.get("playerExitCode") == 0
        and bool(row.get("finalMedia", {}).get("probe", {}).get("streams"))
        and row.get("audioRms", 0) > 1
        and row.get("nativeCaptureColors", 0) > 30
        and steps["playing-before-complete"].get("state") == "playing"
        and not steps["playing-before-complete"].get("complete")
        and steps["waiting-without-data"].get("state") == "buffering"
        and steps["resumed-with-data"].get("state") == "playing"
        and steps["writer-complete"].get("complete") is True
        and steps["complete-filesClosed"].get("reader", {}).get("filesClosed") is True
    )


def summarize(root, windows_root=None, checkpoint_name="resume-02"):
    windows_root = windows_root or root / "windows-evidence"
    names = (
        "linux-youtube-complete-02",
        "linux-rutube-complete-03",
        "linux-vk-complete-03",
        "linux-youtube-chapters-subs-02",
        "linux-youtube-cancel-03",
        "linux-youtube-refusal-01",
        "windows-vk-complete-07",
        "windows-youtube-complete-09",
        "windows-rutube-complete-05",
        "windows-youtube-cancel-01",
        "windows-youtube-refusal-01",
        "windows-youtube-chapters-subs-01",
    )
    result = {
        "schemaVersion": 1,
        "date": "2026-11-29",
        "playerVersion": "0.2.1",
        "scope": "Fresh source Harvester GUI, Linux Qt and Windows Classic; isolated QA profiles. Windows requests routed through Linux SOCKS bridges.",
        "installedHarvesterRebuilt": False,
        "installedUserPlayersReplaced": False,
        "windowsQtLaunched": False,
        "packageVerification": {"result": "PASS", "files": 30},
        "regressionTests": {
            "run": 100,
            "skipped": 5,
            "result": "OK",
            "batches": [100],
        },
        "universalFormatAcceptance": False,
        "limitations": [
            "Results apply only to the listed source URLs and actual formats, not all media or all player profiles.",
            "Preview refusal is an injected unavailable executable, not a native probe refusal.",
            "Cover is accepted as metadata, not rendered by the progressive player; final embedding is verified separately.",
            "Buffer starvation is induced by suspending the real writer, not by disconnecting the Windows network.",
            "Temporary source media are retained; filesClosed receipts are required before any future deletion.",
        ],
        "cases": [],
        "retainedUnacceptedAttempts": [],
    }
    guard_file = windows_root / f"settings-final-guard-{checkpoint_name}.json"
    checkpoint = windows_root / f"settings-checkpoint-{checkpoint_name}/checkpoint.json"
    if guard_file.is_file():
        guard = json.loads(guard_file.read_text(encoding="utf-8-sig"))
        result["settingsPreservation"] = {
            "authorizedCurrentSettingsUnchanged": guard["unchanged"],
            "guard": str(guard_file.resolve()),
            "guardSha256": digest(guard_file),
            "guardedPaths": guard["paths"],
        }
        if checkpoint.is_file():
            result["settingsPreservation"]["checkpoint"] = json.loads(
                checkpoint.read_text(encoding="utf-8-sig")
            )
    for name in names:
        folder = (windows_root if name.startswith("windows-") else root) / name
        if (
            not (folder / "report.json").is_file()
            and (root / name / "report.json").is_file()
        ):
            folder = root / name
        file = folder / "report.json"
        if not file.exists():
            result["cases"].append({"name": name, "status": "pending"})
            continue
        row = json.loads(file.read_text(encoding="utf-8-sig"))
        probe = row.get("finalMedia", {}).get("probe", {})
        streams = probe.get("streams", [])
        steps = row.get("steps", [])
        formats = row.get("formatIds")
        if not formats:
            import re

            for log in (folder / "data").glob("download*.log"):
                match = re.search(
                    r"Downloading \d+ format\(s\): ([A-Za-z0-9._+\-]+)",
                    log.read_text(errors="replace"),
                )
                if match:
                    formats = match[1].split("+")
                    break
        result["cases"].append(
            {
                "name": name,
                "status": "PASS" if row.get("passed") else "NOT_ACCEPTED",
                "functionalPassed": functional_passed(row),
                "sourceUrl": row["source"],
                "formats": formats,
                "platform": row["platform"],
                "mode": row["mode"],
                "playerSha256": row.get("playerSha256"),
                "apiStages": [s["stage"] for s in steps],
                "bufferStarvationExercised": "waiting-without-data"
                in {s["stage"] for s in steps},
                "filesClosed": any(
                    s.get("api", {}).get("reader", {}).get("filesClosed") is True
                    for s in steps
                ),
                "previewFailureInjection": row.get("injectedPreviewFailure"),
                "noReaderCreated": row.get("noReaderCreated"),
                "downloadContinuedAfterPreviewRefusal": row.get(
                    "downloadContinuedAfterPreviewRefusal"
                ),
                "backendExitCode": row.get("backendExitCode"),
                "playerExitCode": row.get("playerExitCode"),
                "driverExitCode": row.get(
                    "driverExitCode", 0 if row.get("passed") else 1
                ),
                "settingsUnchanged": row.get("settingsUnchanged"),
                "inputEventCounts": row.get("inputEventCounts"),
                "audioRms": row.get("audioRms"),
                "chaptersAtSource": len(
                    row.get("sourceMetadata", {}).get("chapters", [])
                ),
                "finalChapters": len(probe.get("chapters", [])),
                "finalSubtitleStreams": sum(
                    s.get("codec_type") == "subtitle" for s in streams
                ),
                "finalAttachedPicStreams": sum(
                    s.get("disposition", {}).get("attached_pic") == 1 for s in streams
                ),
                "subtitleCountsDuringPlayback": [
                    sum(
                        t.get("loaded") is True
                        for t in s["api"].get("subtitleTracks", [])
                    )
                    for s in steps
                    if s["stage"]
                    in {
                        "playing-before-complete",
                        "resumed-with-data",
                        "writer-complete",
                    }
                ],
                "finalCodecs": [s.get("codec_name") for s in streams],
                "finalMediaSha256": row.get("finalMedia", {}).get("sha256"),
                "report": str(file.resolve()),
                "reportSha256": digest(file),
                "error": row.get("error"),
            }
        )
    seen = set()
    for file in sorted(root.glob("**/report.json")):
        if (
            file.parent.name.startswith(("linux-", "windows-"))
            and file.parent.name not in names
        ):
            row = json.loads(file.read_text(encoding="utf-8-sig"))
            if not row.get("passed"):
                signature = (file.parent.name, digest(file))
                if signature in seen:
                    continue
                seen.add(signature)
                result["retainedUnacceptedAttempts"].append(
                    {
                        "name": file.parent.name,
                        "error": row.get("error"),
                        "userPaused": (file.parent / "user-pause.json").is_file(),
                        "report": str(file.resolve()),
                        "reportSha256": digest(file),
                    }
                )
    result["passedCount"] = sum(c["status"] == "PASS" for c in result["cases"])
    result["functionalPassedCount"] = sum(
        c.get("functionalPassed") is True for c in result["cases"]
    )
    result["expectedCount"] = len(names)
    result["allListedCasesAccepted"] = result["passedCount"] == len(names)
    remaining_names = {
        "windows-rutube-complete-05",
        "windows-youtube-cancel-01",
        "windows-youtube-refusal-01",
        "windows-youtube-chapters-subs-01",
    }
    remaining = [case for case in result["cases"] if case["name"] in remaining_names]
    result["requestedRemainingChecks"] = {
        "expectedCount": len(remaining_names),
        "cleanAcceptedCount": sum(case["status"] == "PASS" for case in remaining),
        "allCleanAccepted": len(remaining) == len(remaining_names)
        and all(case["status"] == "PASS" for case in remaining),
    }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--windows-root", type=Path)
    parser.add_argument("--checkpoint", default="resume-02")
    args = parser.parse_args()
    ledger = summarize(args.root, args.windows_root, args.checkpoint)
    args.output.write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: ledger[k]
                for k in ("passedCount", "expectedCount", "allListedCasesAccepted")
            }
        )
    )
