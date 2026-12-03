"""Sequential controller for the explicitly authorized remote Classic QA."""

import base64
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.summarize_foxicmp_live import functional_passed

REMOTE = "User@192.168.11.1"
ROOT = r"C:\Users\User\AppData\Local\YTD-FoxicMP-QA\20261129-021"


def powershell(script):
    prefix = "$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue';[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    encoded = base64.b64encode((prefix + script).encode("utf-16-le")).decode()
    result = subprocess.run(
        [
            "ssh",
            "-oBatchMode=yes",
            "-oConnectTimeout=8",
            REMOTE,
            "powershell -NoProfile -EncodedCommand " + encoded,
        ],
        capture_output=True,
        timeout=25,
        check=True,
    )
    return result.stdout.decode("utf-8-sig").strip()


def status(name):
    return json.loads(
        powershell(
            f"$r='{ROOT}';$n='{name}';"
            'if (!(Test-Path "$r\\$n\\report.json") -or !(Test-Path "$r\\$n\\last-observation.json")) {@{name=$n;done=$false;waiting="startup"}|ConvertTo-Json -Compress;exit 0};'
            '$j=Get-Content -Raw -Encoding UTF8 "$r\\$n\\report.json"|ConvertFrom-Json;'
            '$o=Get-Content -Raw -Encoding UTF8 "$r\\$n\\last-observation.json"|ConvertFrom-Json;'
            '$exitPath="$r\\$n.exit";'
            "@{name=$n;done=(Test-Path $exitPath);passed=$j.passed;error=$j.error;"
            "waiting=$o.waiting;state=$o.value.state;position=$o.value.positionSeconds;"
            "stages=@($j.steps.stage);backendExitCode=$j.backendExitCode;playerExitCode=$j.playerExitCode;"
            "input=$j.inputEventCounts;settingsUnchanged=$j.settingsUnchanged;"
            "driverExitCode=$(if(Test-Path $exitPath){[int][IO.File]::ReadAllText($exitPath)}else{$null})}|ConvertTo-Json -Depth 5 -Compress"
        )
    )


def wait(name):
    deadline = time.monotonic() + 1100
    while time.monotonic() < deadline:
        try:
            row = status(name)
        except (subprocess.CalledProcessError, json.JSONDecodeError) as error:
            print(
                f"Transient status-read error: {name}: {type(error).__name__}",
                flush=True,
            )
            time.sleep(5)
            continue
        print(json.dumps(row, ensure_ascii=False), flush=True)
        if row["done"]:
            if not row["passed"] or str(row["driverExitCode"]).strip() != "0":
                report = json.loads(
                    powershell(
                        f"Get-Content -Raw -Encoding UTF8 '{ROOT}\\{name}\\report.json'"
                    )
                )
                if (
                    functional_passed(report)
                    and report.get("settingsUnchanged") is True
                    and report.get("externalInputUnchanged") is False
                    and report.get("inputEventCounts", {}).get("monitorStopped") is True
                    and not report.get("inputEventCounts", {}).get("error")
                ):
                    print(
                        json.dumps(
                            {
                                "name": name,
                                "classification": "FUNCTIONAL_ONLY_EXTERNAL_INPUT",
                                "cleanUiAccepted": False,
                            }
                        ),
                        flush=True,
                    )
                    return
                raise RuntimeError("QA case did not pass: " + name)
            return
        time.sleep(15)
    raise TimeoutError(name)


def main():
    wait("windows-vk-complete-07")
    for name, url, mode, port, rate, audio, skip_stall in (
        (
            "windows-youtube-complete-09",
            "https://www.youtube.com/watch?v=aqz-KE-bpKQ",
            "complete",
            19089,
            "256K",
            "140",
            False,
        ),
        (
            "windows-rutube-complete-05",
            "https://rutube.ru/video/3eac3b4561676c17df9132a9a1e62e3e/",
            "complete",
            19090,
            "256K",
            "140",
            False,
        ),
        (
            "windows-youtube-cancel-01",
            "https://www.youtube.com/watch?v=aqz-KE-bpKQ",
            "cancel",
            19089,
            "128K",
            "140",
            False,
        ),
        (
            "windows-youtube-refusal-01",
            "https://www.youtube.com/watch?v=aqz-KE-bpKQ",
            "refuse-preview",
            19089,
            "2M",
            "140",
            False,
        ),
        (
            "windows-youtube-chapters-subs-01",
            "https://www.youtube.com/watch?v=aircAruvnKk",
            "complete",
            19089,
            "512K",
            "auto",
            True,
        ),
    ):
        print(
            powershell(
                f"if(Test-Path '{ROOT}\\{name}') {{ Write-Output 'Resuming existing QA case {name}';exit 0 }};"
                f"& '{ROOT}\\start_harvester_live_windows.ps1' -Name '{name}' -Url '{url}' "
                f"-Mode '{mode}' -Proxy 'socks5://127.0.0.1:{port}' -Rate '{rate}' -AudioFormatId '{audio}'"
                + (" -SkipStall" if skip_stall else "")
            ),
            flush=True,
        )
        wait(name)


if __name__ == "__main__":
    main()
