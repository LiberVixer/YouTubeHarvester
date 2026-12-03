param(
    [string]$Root="$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261129-021",
    [string]$Name='resume-01'
)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
if($Name -notmatch '^[A-Za-z0-9-]+$') {throw 'Invalid checkpoint name'}
if(Get-CimInstance Win32_Process|Where-Object {$_.Name -match '^FoxicMP.*\.exe$'}) {
    throw 'A user player is running; do not close it or alter its profile automatically'
}
$destination=Join-Path $Root "settings-baseline-$Name.json"
$backup=Join-Path $Root "settings-checkpoint-$Name"
if((Test-Path $destination) -or (Test-Path $backup)) {throw 'Checkpoint already exists'}
[IO.Directory]::CreateDirectory($backup)|Out-Null
$original=Get-Content -Raw -Encoding UTF8 (Join-Path $Root 'settings-baseline.json')|ConvertFrom-Json
$current=@{}
$changes=@()
$index=0
foreach($item in $original.PSObject.Properties) {
    $path=$item.Name
    $hash=if(Test-Path -LiteralPath $path) {(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}else{$null}
    $current[$path]=$hash
    if($hash -ne $item.Value) {$changes+=@{path=$path;original=$item.Value;current=$hash}}
    if($null -ne $hash -and [IO.Path]::GetExtension($path) -in @('.ini','.json')) {
        Copy-Item -LiteralPath $path -Destination (Join-Path $backup ("$index-"+[IO.Path]::GetFileName($path)))
    }
    $index++
}
$current|ConvertTo-Json|Set-Content -Encoding UTF8 $destination
@{baseline=$destination;backup=$backup;changesSinceOriginal=$changes;userRequestedCurrentSettings=$true;created=(Get-Date -Format o)}|ConvertTo-Json -Depth 5|Set-Content -Encoding UTF8 (Join-Path $backup 'checkpoint.json')
@{baseline=$destination;backedUpSettings=@(Get-ChildItem $backup -File|Where-Object {$_.Name -ne 'checkpoint.json'}).Count;changesSinceOriginal=$changes}|ConvertTo-Json -Depth 5
