# Offline Windows Build

Target machine for the 1.2.2 Windows build:

- Python 3.12 x64 (matches the release lock and CI)
- Git for Windows x64
- Inno Setup 7.1 (Inno Setup 6 is also supported)
- WiX Toolset 7
- No internet access

## 1. Prepare Files On A Machine With Internet

Use a Windows x64 machine with the same Python version as the offline target
machine. For Python 3.12:

```powershell
git clone https://github.com/LiberVixer/YouTubeHarvester.git
cd YouTubeHarvester
py -3.12 -m pip download -r requirements-windows-lock.txt -d wheelhouse
```

Download the Windows x64 FFmpeg 9.1 essentials build and retain its original
`LICENSE` beside the `bin` directory containing `ffmpeg.exe` and `ffprobe.exe`.

Download Windows x64 Deno 2.9.8 from the Deno GitHub releases and put
`deno.exe` into a folder named `deno`. Download `deno`, not `denort`.

```text
YouTubeHarvester-1.2.2-offline\
  deno\
    deno.exe
  ffmpeg\
    LICENSE
    bin\
      ffmpeg.exe
      ffprobe.exe
  source\
  wheelhouse\
```

On Linux, download the fully pinned Windows wheels without evaluating Linux
transitive dependency markers; the lock already lists all Windows dependencies:

```bash
python3 -m pip download --no-deps --only-binary=:all: --platform win_amd64 \
  --python-version 312 --implementation cp --abi cp312 \
  -r requirements-windows-lock.txt -d wheelhouse
```

Copy the whole `YouTubeHarvester` folder, including the new `wheelhouse`,
`ffmpeg`, and `deno` folders, to the offline Windows machine.

If you already copied the repository another way, copy only `wheelhouse` into the
project root:

```text
YouTubeHarvester\
  deno\
  ffmpeg\
  wheelhouse\
  packaging\
  tray_launcher.py
  ...
```

Stage the pinned Classic portable distribution into a new `source/FoxicMP`
folder with `scripts/fetch_foxicmp.py --platform windows --archive <zip>
--output <new-folder>` before building. Do not copy a personal player profile.
Windows release testing uses Classic only, not Windows Qt.

## 2. Check Offline Windows Machine

Open PowerShell in the project root and check:

```powershell
python --version
git --version
ISCC.exe /?
wix --version
```

If `ISCC.exe` or `wix` is not found, add the Inno Setup and WiX `bin` folders to
`PATH`, then open PowerShell again.

## 3. Build Release Files Offline

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_release.ps1 -Offline -Wheelhouse .\wheelhouse
```

If `ffmpeg` is stored elsewhere, pass it explicitly:

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_release.ps1 -Offline -Wheelhouse .\wheelhouse -FfmpegDir C:\path\to\ffmpeg\bin -DenoDir C:\path\to\deno
```

Expected output files:

```text
dist\release\YouTubeHarvester_1.2.2_windows_portable.zip
dist\release\YouTubeHarvester_1.2.2_windows_setup.exe
dist\release\YouTubeHarvester_1.2.2_windows_x64.msi
dist\release\SHA256SUMS-windows.txt
```

## 4. If MSI Fails

The portable ZIP and Inno Setup EXE can still be valid even if MSI fails.
For WiX 7, make sure `wix.exe` is available in `PATH`.

The build script also supports old WiX 3 tools (`heat.exe`, `candle.exe`,
`light.exe`) as a fallback, but WiX 7 should be preferred.
