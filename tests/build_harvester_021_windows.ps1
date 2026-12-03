param([string]$Root="$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261129-install-021")
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$source=Join-Path $Root 'source'
$old="$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261122\harvester-build-20261122\source"
if(Test-Path $source) {throw 'Do not overwrite a build staging tree'}
Expand-Archive -LiteralPath (Join-Path $Root 'source.zip') -DestinationPath $source
Copy-Item -LiteralPath (Join-Path $old '.venv') -Destination (Join-Path $source '.venv') -Recurse
$wheelhouse=Join-Path $source 'wheelhouse'
[IO.Directory]::CreateDirectory($wheelhouse)|Out-Null
$classic=Join-Path $source 'FoxicMP'
[IO.Directory]::CreateDirectory($classic)|Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip=[IO.Compression.ZipFile]::OpenRead((Join-Path $Root 'classic.zip'))
try {
    foreach($entry in $zip.Entries) {
        $relative=$entry.FullName.Substring($entry.FullName.IndexOf('/')+1)
        if(-not $relative -or $entry.FullName.EndsWith('/') -or [IO.Path]::GetExtension($relative) -eq '.ini') {continue}
        $target=Join-Path $classic $relative
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))|Out-Null
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry,$target,$false)
    }
} finally {$zip.Dispose()}
$expected='58877d162c4182e6cf31b405c21e59a39a6a541d5f33caa03f6ffb8170a8d1e7'
if((Get-FileHash "$classic\FoxicMP64.exe" -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) {throw 'Classic payload hash mismatch'}
$internal="$env:LOCALAPPDATA\Programs\YouTube Harvester\_internal"
& "$source\packaging\windows\build_windows.ps1" -Offline -Wheelhouse $wheelhouse -FfmpegDir "$internal\ffmpeg" -DenoDir "$internal\deno" -SkipFfmpegDownload -SkipDenoDownload
if($LASTEXITCODE -ne 0) {throw 'Harvester build failed'}
$app=Join-Path $source 'dist\windows\YouTubeHarvester'
[IO.File]::WriteAllText("$app\FoxicMP\FoxicMP64.ini","[Settings]`r`nContextMenuPrompted=1`r`nContextMenuEnabled=0`r`n[Settings\Updater]`r`nUpdaterAutoCheck=0`r`n",[Text.Encoding]::ASCII)
$iscc='C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
& $iscc /DAppVersion=1.2.1 "/DSourceDir=$app" "/DOutputDir=$Root" "$source\packaging\windows\YouTubeHarvester.iss"
if($LASTEXITCODE -ne 0) {throw 'Installer build failed'}
@{app=$app;exeSha256=(Get-FileHash "$app\YouTubeHarvester.exe" -Algorithm SHA256).Hash.ToLowerInvariant();playerSha256=(Get-FileHash "$app\FoxicMP\FoxicMP64.exe" -Algorithm SHA256).Hash.ToLowerInvariant();offline=$true}|ConvertTo-Json|Set-Content -Encoding UTF8 (Join-Path $Root 'build.json')
