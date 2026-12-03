param(
    [Parameter(Mandatory=$true)][string]$Root,
    [Parameter(Mandatory=$true)][string]$RunName,
    [ValidateSet("classic")][string]$Edition = "classic",
    [string]$Case = "h264-aac",
    [string]$Fixtures = "",
    [switch]$WaitForFinalInstall
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$python = Join-Path $Root "harvester-build-20261122\source\.venv\Scripts\python.exe"
$source = Join-Path $Root "source"
if (-not $Fixtures) { $Fixtures = Join-Path $source "fixtures" }
$env:PYTHONUTF8 = "1"
$env:PYTHONUNBUFFERED = "1"
$env:PYTHONPATH = $source
$env:QT_QPA_PLATFORM = "windows"
$log = Join-Path $Root "$RunName.log"
Set-Location $source
try {
    if ($WaitForFinalInstall) {
        $marker = Join-Path $Root "harvester-build-20261122\installation-final.json"
        $deadline = (Get-Date).AddMinutes(8)
        while (-not (Test-Path $marker)) {
            if ((Get-Date) -gt $deadline) { throw "Final installation did not become ready" }
            Start-Sleep -Seconds 2
        }
        $installed = Get-Content $marker -Raw | ConvertFrom-Json
        $hash = (Get-FileHash -LiteralPath $installed.installedExe -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($hash -ne $installed.exeSha256) { throw "Installed EXE does not match final build" }
    }
    $ErrorActionPreference = "Continue"
    $player = if ($Edition -eq "qt") { "C:\FoxBroxer\Prg\FoxicMPq\FoxicMPq.exe" } else { "C:\FoxBroxer\Prg\FoxicMP\FoxicMP64.exe" }
    & $python "$source\tests\run_harvester_installed_acceptance.py" `
        --harvester "$env:LOCALAPPDATA\Programs\YouTube Harvester\YouTubeHarvester.exe" `
        --player $player --edition $Edition --case $Case `
        --fixtures $Fixtures --work (Join-Path $Root $RunName) *> $log
    $result = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
} catch {
    $_ | Out-String | Add-Content $log
    $result = 1
}
[IO.File]::WriteAllText((Join-Path $Root "$RunName.exit"), [string]$result)
exit $result
