param([string]$Root = "$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261129-021")
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$playerRoot = Join-Path $Root "player"
if (-not (Test-Path $playerRoot)) {
    Expand-Archive -LiteralPath (Join-Path $Root "classic.zip") -DestinationPath $playerRoot
}
$player = Join-Path $playerRoot "FoxicMPClassic-0.2.1-windows-x64\FoxicMP64.exe"
$baseline = @{}
$paths = @("C:\FoxBroxer\Prg\FoxicMP\FoxicMP64.ini", "C:\FoxBroxer\Prg\FoxicMPq\FoxicMPQt.ini",
    "$env:LOCALAPPDATA\YouTubeHarvester\settings.json", "$env:APPDATA\YouTubeHarvester\settings.json",
    "$env:LOCALAPPDATA\Programs\YouTube Harvester\YouTubeHarvester.exe")
foreach ($path in $paths) {
    $baseline[$path] = if (Test-Path -LiteralPath $path) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() } else { $null }
}
if (-not (Test-Path (Join-Path $Root "settings-baseline.json"))) {
    $baseline | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Root "settings-baseline.json") -Encoding UTF8
}
$output = Join-Path $Root "classic-discovery.json"
$process = Start-Process -FilePath $player -ArgumentList "--progressive-api-info" -Wait -PassThru `
    -RedirectStandardOutput $output -RedirectStandardError (Join-Path $Root "classic-discovery.stderr")
$apiExit = $process.ExitCode
if ($apiExit -ne 0) { throw "Classic discovery failed: $apiExit" }
$info = Get-Content -LiteralPath $output -Raw
$parsed = $info | ConvertFrom-Json
$result = @{ player=$player; sha256=(Get-FileHash -LiteralPath $player -Algorithm SHA256).Hash.ToLowerInvariant();
    apiExitCode=$apiExit; transport=$parsed.transport; profile=$parsed.profile; profileSelectable=$parsed.profileSelectable;
    schema2=$parsed.playbackSchemaVersions; guardedPaths=$baseline.Count; guiStarted=$false }
$result | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Root "preparation.json") -Encoding UTF8
$result | ConvertTo-Json
