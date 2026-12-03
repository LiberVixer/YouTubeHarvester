param(
    [Parameter(Mandatory=$true)][string]$Root,
    [Parameter(Mandatory=$true)][ValidateSet("classic")][string]$Edition,
    [Parameter(Mandatory=$true)][string]$RunName,
    [string]$Cases = "h264-aac,vp9-opus,av1-opus,muxed",
    [switch]$Gui,
    [switch]$ManifestPulse,
    [switch]$DiagnosticNoLiveSubtitles,
    [switch]$DiagnosticLateSubtitles,
    [switch]$DiagnosticClassicSrt,
    [string]$PlayerPath = "",
    [string]$ThreadSnapshot = "",
    [string]$ExceptionDebugger = "",
    [string]$SubtitleLabel = "",
    [switch]$ProviderDiagnostics,
    [switch]$PlayerScreenshot,
    [switch]$HarvesterGui,
    [switch]$InstalledPlayer
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$source = Join-Path $Root "source"
$python = "C:\Users\User\AppData\Local\Programs\Python\Python311\python.exe"
$tools = "E:\Programs\MPMY-src\_bin\harvester-test\tools"
$playerName = if ($Edition -eq "qt") { "FoxicMPq.exe" } else { "FoxicMP64.exe" }
$player = Join-Path (Join-Path (Join-Path $Root "players") $Edition) $playerName
if ($PlayerPath) { $player = $PlayerPath }
$env:PYTHONUTF8 = "1"
$env:PYTHONUNBUFFERED = "1"
$env:PYTHONPATH = "$source\vendor\python;$source\vendor\yt-dlp.zip;$source"
$env:QT_QPA_PLATFORM = "windows"
$env:HTTP_PROXY = ""
$env:HTTPS_PROXY = ""
$env:ALL_PROXY = ""
$env:NO_PROXY = "127.0.0.1,localhost"
$env:YTD_QA_CRASH_REPORT = Join-Path $Root "$RunName-native-crash.txt"
Set-Location $source
$log = Join-Path $Root "$RunName.log"
try {
    # Windows PowerShell 5 treats native stderr (including unittest dots) as
    # error records. Preserve it in the log; judge the native exit code only.
    $ErrorActionPreference = "Continue"
    if ($Gui) {
        $env:YTD_TEST_QPA = "windows"
        $env:YTD_QA_SCREENSHOT = Join-Path $Root "$RunName.png"
        & $python -m unittest tests.test_progressive_gui *> $log
    } else {
        $extra = @()
        if ($ManifestPulse) { $extra += "--manifest-pulse" }
        if ($DiagnosticNoLiveSubtitles) { $extra += "--diagnostic-no-live-subtitles" }
        if ($DiagnosticLateSubtitles) { $extra += "--diagnostic-late-subtitles" }
        if ($DiagnosticClassicSrt) { $extra += "--diagnostic-classic-srt" }
        if ($ThreadSnapshot) { $extra += @("--thread-snapshot", $ThreadSnapshot) }
        if ($ExceptionDebugger) { $extra += @("--exception-debugger", $ExceptionDebugger) }
        if ($SubtitleLabel) { $extra += @("--subtitle-label", $SubtitleLabel) }
        if ($ProviderDiagnostics) { $extra += "--provider-diagnostics" }
        if ($PlayerScreenshot) { $extra += "--player-screenshot" }
        if ($HarvesterGui) { $extra += "--harvester-gui" }
        if ($InstalledPlayer) { $extra += "--installed-player" }
        & $python "$source\tests\run_foxicmp_offline_acceptance.py" `
            --fixtures "$source\fixtures" --player $player --work (Join-Path $Root $RunName) `
            --ffmpeg "$tools\ffmpeg.exe" --ffprobe "$tools\ffprobe.exe" --cases $Cases --reopen @extra *> $log
    }
    $result = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
} catch {
    $_ | Out-String | Add-Content $log
    $result = 1
}
[IO.File]::WriteAllText((Join-Path $Root "$RunName.exit"), [string]$result)
exit $result
