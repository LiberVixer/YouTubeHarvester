param(
    [string]$Root="$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261129-install-021",
    [string]$Name='windows-installed-metadata-01'
)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$qa="$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261129-021"
$python="$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261122\harvester-build-20261122\source\.venv\Scripts\python.exe"
$env:PYTHONPATH="$qa\deps;$qa\source"
$env:PYTHONUTF8='1'
$env:PYTHONUNBUFFERED='1'
$env:YTH_WINDOWS_QA_FREE='1'
$env:QT_QPA_PLATFORM='windows'
$env:PATH="$env:LOCALAPPDATA\Programs\YouTube Harvester\_internal\ffmpeg;$env:PATH"
$exe="$env:LOCALAPPDATA\Programs\YouTube Harvester\YouTubeHarvester.exe"
$player="$env:LOCALAPPDATA\Programs\YouTube Harvester\FoxicMP\FoxicMP64.exe"
if((Test-Path "$Root\$Name") -or -not (Test-Path "$Root\installation.json")){throw 'Existing test or unfinished installation'}
$profile=Join-Path (Split-Path $player -Parent) 'FoxicMP64.ini'
$profileBackup=Join-Path $Root "$Name-profile-before.ini"
$profileHash=(Get-FileHash $profile -Algorithm SHA256).Hash.ToLowerInvariant()
Copy-Item -LiteralPath $profile -Destination $profileBackup
$ErrorActionPreference='Continue'
& $python "$qa\source\tests\run_harvester_live_preview.py" --harvester $exe --player $player --url 'https://www.youtube.com/watch?v=aircAruvnKk' --audio-format-id auto --skip-stall --rate 512K --proxy socks5://127.0.0.1:19089 --work "$Root\$Name" *> "$Root\$Name.log"
$code=$LASTEXITCODE
$active=@(Get-CimInstance Win32_Process|Where-Object {$_.ExecutablePath -eq $player})
if($active.Count -eq 0){
    Copy-Item -LiteralPath $profileBackup -Destination $profile
    $restored=(Get-FileHash $profile -Algorithm SHA256).Hash.ToLowerInvariant() -eq $profileHash
    @{profileRestored=$restored;sha256=$profileHash}|ConvertTo-Json|Set-Content -Encoding UTF8 "$Root\$Name-profile-restored.json"
    if(-not $restored){$code=1}
}else{$code=1}
[IO.File]::WriteAllText("$Root\$Name.exit",[string]$code)
exit $code
