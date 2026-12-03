param(
    [string]$Root="$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261129-021",
    [string]$BaselineName='settings-baseline.json',
    [string]$GuardName='settings-final-guard.json'
)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$before=Get-Content -Raw -Encoding UTF8 (Join-Path $Root $BaselineName)|ConvertFrom-Json
$checks=@()
foreach($item in $before.PSObject.Properties) {
    $after=if(Test-Path -LiteralPath $item.Name) {(Get-FileHash -LiteralPath $item.Name -Algorithm SHA256).Hash.ToLowerInvariant()} else {$null}
    $checks+=@{path=$item.Name;before=$item.Value;after=$after;unchanged=($item.Value -eq $after)}
}
$guard=@{baseline=$BaselineName;paths=$checks;unchanged=(@($checks|Where-Object {-not $_.unchanged}).Count -eq 0)}
$guard|ConvertTo-Json -Depth 5|Set-Content -Encoding UTF8 (Join-Path $Root $GuardName)
$running=@(Get-ScheduledTask -TaskName 'YTH-FoxicMP021-*' | Where-Object {$_.State -eq 'Running'})
if($running.Count) {throw 'QA tasks are still running; evidence is not final'}
$destination=Join-Path $Root ("windows-evidence-"+(Get-Date -Format 'yyyyMMdd-HHmmss')+'.zip')
if(Test-Path $destination) {throw 'Evidence archive already exists'}
Add-Type -AssemblyName System.IO.Compression.FileSystem
Add-Type -AssemblyName System.IO.Compression
$zip=[IO.Compression.ZipFile]::Open($destination,[IO.Compression.ZipArchiveMode]::Create)
try {
    $files=@(Get-ChildItem -LiteralPath $Root -File | Where-Object {$_.Name -match '^(settings-|preparation|classic-discovery|windows-)' -and $_.Extension -in @('.json','.exit','.log')})
    foreach($directory in Get-ChildItem -LiteralPath $Root -Directory -Filter 'windows-*') {
        $files+=@(Get-ChildItem -LiteralPath $directory.FullName -Recurse -File | Where-Object {$_.Extension -in @('.json','.png','.log','.exit')})
    }
    foreach($directory in Get-ChildItem -LiteralPath $Root -Directory -Filter 'settings-checkpoint-*') {
        $files+=@(Get-ChildItem -LiteralPath $directory.FullName -File -Filter 'checkpoint.json')
    }
    foreach($file in $files) {
        $relative=$file.FullName.Substring($Root.Length+1).Replace('\','/')
        [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$file.FullName,$relative,[IO.Compression.CompressionLevel]::Optimal)|Out-Null
    }
} finally {$zip.Dispose()}
@{archive=$destination;files=$files.Count;settingsUnchanged=$guard.unchanged;sha256=(Get-FileHash $destination -Algorithm SHA256).Hash.ToLowerInvariant()}|ConvertTo-Json -Compress
if(-not $guard.unchanged) {throw 'Protected settings or installed application changed'}
