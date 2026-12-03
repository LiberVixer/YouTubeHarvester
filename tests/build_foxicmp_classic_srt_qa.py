"""Build a private Classic QA copy from local, coherent MSVC objects."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


def read_rsp(path):
    raw = path.read_bytes()
    return raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf-8-sig")


def build(source, qa, name, base=None, diagnostic=False, skip_main=False, api_only=False, startup=False):
    output = qa / name
    output.mkdir(exist_ok=False)
    normal = base or source / "_bin/m4a-classic-build"
    for pattern in ("*.obj", "*.iobj", "*.ipdb"):
        for path in normal.glob(pattern):
            shutil.copyfile(path, output / path.name)
    vc = r"C:\Program Files\Microsoft Visual Studio\18\Enterprise\VC\Auxiliary\Build\vcvars64.bat"
    short = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetShortPathNameW(vc, short, len(short)):
        raise OSError("Developer environment not found")
    result = subprocess.run(["cmd.exe", "/d", "/c", "call " + short.value + " >nul && set"],
                            capture_output=True, check=True)
    env = dict(line.split("=", 1) for line in result.stdout.decode("mbcs").splitlines()
               if "=" in line and not line.startswith("="))
    path = next(value for key, value in env.items() if key.lower() == "path")
    receipts = {}
    def run(step, program, arguments):
        with (output / (step + ".log")).open("wb") as log:
            process = subprocess.run([shutil.which(program, path=path), *arguments],
                                     cwd=source, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
        receipts[step] = process.returncode
        (output / (step + ".exit")).write_text(str(process.returncode))
        print(step, process.returncode, flush=True)
        if process.returncode:
            raise RuntimeError(str(output / (step + ".log")))
    units = [("MainFrm", source / "_bin/additional-layouts/mainwindow.rsp"),
             ("HarvesterSession", source / "_bin/m4a-classic-build/session.rsp"),
             ("ClassicProgressiveApi", source / "_bin/m4a-classic-build/api.rsp")]
    if startup:
        units.append(("mplayerc", source / "_bin/additional-layouts/mainwindow.rsp"))
    for unit, response in units:
        if startup and unit == "HarvesterSession":
            continue
        if api_only and unit != "ClassicProgressiveApi":
            continue
        if not (api_only or startup) and (skip_main and unit == "MainFrm" or base and unit != "MainFrm"):
            continue
        text = read_rsp(response)
        if unit == "mplayerc":
            text = re.sub(r"MainFrm\.cpp", "mplayerc.cpp", text, flags=re.IGNORECASE)
        text = re.sub(r'/Fo"[^"]*"', lambda _: '/Fo"' + str(output / (unit + ".obj")) + '"', text)
        text = re.sub(r'/Fd"[^"]*"', lambda _: '/Fd"' + str(output / (unit + ".pdb")) + '"', text)
        text += " /Y-"
        if diagnostic:
            text += ' /FI"' + str(qa / "source/tests/foxicmp_classic_srt_crash_qa.h") + '"'
        rsp = output / (unit + ".rsp")
        rsp.write_text(text, encoding="utf-16")
        run(unit, "cl.exe", ["@" + str(rsp)])
    text = read_rsp(normal / "link.rsp")
    for old in (str(normal), str(normal).replace("\\", "/")):
        text = re.sub(re.escape(old), lambda _: str(output), text, flags=re.IGNORECASE)
    text += ' /DEBUG /PDB:"' + str(output / "FoxicMP64.pdb") + '"'
    rsp = output / "link.rsp"
    rsp.write_text(text, encoding="utf-16")
    run("link", "link.exe", ["@" + str(rsp)])
    (output / "build.json").write_text(json.dumps({"exitCodes": receipts, "source": str(source)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--qa", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--diagnostic", action="store_true")
    parser.add_argument("--skip-main", action="store_true")
    parser.add_argument("--api-only", action="store_true")
    parser.add_argument("--startup", action="store_true")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Windows MSVC required")
    build(args.source.resolve(), args.qa.resolve(), args.name, args.base, args.diagnostic, args.skip_main, args.api_only, args.startup)
