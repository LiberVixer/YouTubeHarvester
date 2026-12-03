param([string]$Root="$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261129-install-021")
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$app="$Root\source\dist\windows\YouTubeHarvester"
$target="$env:LOCALAPPDATA\Programs\YouTube Harvester"
$backup=Join-Path $Root 'rollback'
if(Test-Path $backup) {throw 'Installation backup already exists'}
if(Get-CimInstance Win32_Process|Where-Object {$_.Name -eq 'YouTubeHarvester.exe' -or $_.Name -eq 'FoxicMP64.exe'}) {throw 'Harvester or Classic is running; do not interrupt it'}
$expected='58877d162c4182e6cf31b405c21e59a39a6a541d5f33caa03f6ffb8170a8d1e7'
if((Get-FileHash "$app\FoxicMP\FoxicMP64.exe" -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) {throw 'Player payload mismatch'}
[IO.File]::WriteAllText("$app\FoxicMP\FoxicMP64.ini","[Settings]`r`nContextMenuPrompted=1`r`nContextMenuEnabled=0`r`n[Settings\Updater]`r`nUpdaterAutoCheck=0`r`n",[Text.Encoding]::ASCII)
$iscc='C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
& $iscc /DAppVersion=1.2.1 "/DSourceDir=$app" "/DOutputDir=$Root" "$Root\source\packaging\windows\YouTubeHarvester.iss" *> "$Root\installer-build.log"
if($LASTEXITCODE -ne 0) {throw 'Installer compilation failed'}
[IO.Directory]::CreateDirectory($backup)|Out-Null
Copy-Item -LiteralPath $target -Destination "$backup\harvester" -Recurse
$paths=@("$env:APPDATA\YouTubeHarvester\settings.json","$env:APPDATA\YouTubeHarvester\schedules.json","$env:APPDATA\YouTubeHarvester\.env","$env:LOCALAPPDATA\YouTubeHarvester\settings.json",'C:\FoxBroxer\Prg\FoxicMP\FoxicMP64.ini','C:\FoxBroxer\Prg\FoxicMPq\FoxicMPQt.ini')
$paths+=@(Get-ChildItem $target -Recurse -File | Where-Object {$_.Extension -in @('.ini','.mpcpl') -or $_.Name -eq 'history.mpc_lst'} | ForEach-Object {$_.FullName})
$before=@{}
$index=0
foreach($path in $paths) {
    $before[$path]=if(Test-Path $path){(Get-FileHash $path -Algorithm SHA256).Hash.ToLowerInvariant()}else{$null}
    if(Test-Path $path){Copy-Item -LiteralPath $path -Destination (Join-Path $backup ("$index-"+[IO.Path]::GetFileName($path)))}
    $index++
}
$before|ConvertTo-Json|Set-Content -Encoding UTF8 "$backup\settings-before.json"
$setup=Join-Path $Root 'YouTubeHarvester_1.2.1_windows_setup.exe'
$process=Start-Process $setup -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/LOG=`"$Root\installer.log`"") -Wait -PassThru
if($process.ExitCode -ne 0){throw "Installer failed: $($process.ExitCode)"}
if(-not (Test-Path "$target\FoxicMP\FoxicMP64.ini")) {
    Copy-Item -LiteralPath 'C:\FoxBroxer\Prg\FoxicMP\FoxicMP64.ini' -Destination "$target\FoxicMP\FoxicMP64.ini"
}
$py="$Root\source\.venv\Scripts\python.exe"
& $py "$Root\source\tests\install_foxicmp_classic_qa.py" --source "$app\FoxicMP" --target 'C:\FoxBroxer\Prg\FoxicMP' --backup "$backup\classic" --expected-sha256 $expected
if($LASTEXITCODE -ne 0) {throw 'External Classic runtime installation failed'}
$after=@{}
foreach($path in $paths) {$after[$path]=if(Test-Path $path){(Get-FileHash $path -Algorithm SHA256).Hash.ToLowerInvariant()}else{$null};if($after[$path] -ne $before[$path]){throw "Personal settings changed: $path"}}
$builtHash=(Get-FileHash "$app\YouTubeHarvester.exe" -Algorithm SHA256).Hash.ToLowerInvariant()
$installedHash=(Get-FileHash "$target\YouTubeHarvester.exe" -Algorithm SHA256).Hash.ToLowerInvariant()
if($builtHash -ne $installedHash){throw 'Installed Harvester differs from build'}
@{installedExe="$target\YouTubeHarvester.exe";exeSha256=$installedHash;player="$target\FoxicMP\FoxicMP64.exe";playerSha256=$expected;settingsUnchanged=$true;settingsBefore=$before;settingsAfter=$after;backup=$backup;installerExitCode=$process.ExitCode;windowsQtModified=$false}|ConvertTo-Json -Depth 5|Set-Content -Encoding UTF8 "$Root\installation.json"
Get-Content -Raw -Encoding UTF8 "$Root\installation.json"
