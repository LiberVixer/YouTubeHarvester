param(
    [string]$Root = "$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261129-021",
    [string]$Name = "youtube-complete-01",
    [string]$Url = "https://www.youtube.com/watch?v=aqz-KE-bpKQ",
    [ValidateSet("complete","cancel","refuse-preview")][string]$Mode = "complete",
    [string]$Proxy = "socks5://127.0.0.1:19089",
    [string]$Rate = "128K",
    [string]$AudioFormatId = "140",
    [switch]$SkipStall,
    [switch]$Prepare
)
$ErrorActionPreference="Stop"
$ProgressPreference="SilentlyContinue"
$python=Join-Path $env:LOCALAPPDATA "YTD-FoxicMP-QA\20261122\harvester-build-20261122\source\.venv\Scripts\python.exe"
$source=Join-Path $Root "source"
if ($Prepare) {
    if (Test-Path $source) { throw "QA source already exists; do not overwrite" }
    Expand-Archive -LiteralPath (Join-Path $Root "harvester-source.zip") -DestinationPath $source
    & $python -m pip install --no-index --find-links (Join-Path $Root "wheels") --target (Join-Path $Root "deps") psutil soundcard numpy cffi
    if ($LASTEXITCODE -ne 0) { throw "Private QA dependencies failed" }
    exit 0
}
$env:PYTHONPATH="$Root\deps;$source"
$env:PYTHONUTF8="1"
$env:PYTHONUNBUFFERED="1"
$env:YTH_WINDOWS_QA_FREE="1"
$env:QT_QPA_PLATFORM="windows"
$env:PATH="$env:LOCALAPPDATA\Programs\YouTube Harvester\_internal\ffmpeg;$env:PATH"
$profile=Join-Path $Root "profiles\$Name"
if (Test-Path $profile) { throw "The private player profile already exists" }
[IO.Directory]::CreateDirectory($profile) | Out-Null
Add-Type @'
using System.Runtime.InteropServices;
public static class FoxicQaLink {
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    public static extern bool CreateHardLink(string name, string existing, System.IntPtr unused);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)]
    public static extern bool WritePrivateProfileString(string section, string key, string value, string path);
}
'@
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip=[IO.Compression.ZipFile]::OpenRead((Join-Path $Root "classic.zip"))
try {
    foreach ($entry in $zip.Entries) {
        $relative=$entry.FullName.Substring($entry.FullName.IndexOf('/')+1)
        if (-not $relative -or $entry.FullName.EndsWith('/')) { continue }
        $target=Join-Path $profile $relative
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
        if ($relative.EndsWith('.ini') -or $relative.EndsWith('.exe')) {
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry,$target,$false)
        } else {
            $existing=Join-Path $Root ("player\FoxicMPClassic-0.2.1-windows-x64\"+$relative)
            if (-not [FoxicQaLink]::CreateHardLink($target,$existing,[IntPtr]::Zero)) { throw "Cannot link immutable QA runtime: $relative" }
        }
    }
} finally { $zip.Dispose() }
$player=Join-Path $profile "FoxicMP64.exe"
if (-not [FoxicQaLink]::WritePrivateProfileString("Settings", "WindowPlacement", "60,60,1120,740,1,0,-1,-1", (Join-Path $profile "FoxicMP64.ini"))) { throw "Cannot position private QA player" }
foreach ($entry in @{ContextMenuPrompted='1';ContextMenuEnabled='0'}.GetEnumerator()) {
    if (-not [FoxicQaLink]::WritePrivateProfileString("Settings", $entry.Key, $entry.Value, (Join-Path $profile "FoxicMP64.ini"))) { throw "Cannot isolate private context-menu preference" }
}
Set-Location $source
$log=Join-Path $Root "$Name.log"
$ErrorActionPreference="Continue"
$arguments=@("$source\tests\run_harvester_live_preview.py",'--url',$Url,'--player',$player,'--work',(Join-Path $Root $Name),'--mode',$Mode,'--proxy',$Proxy,'--rate',$Rate,'--audio-format-id',$AudioFormatId)
if ($SkipStall) {$arguments+='--skip-stall'}
& $python @arguments *> $log
$result=$LASTEXITCODE
[IO.File]::WriteAllText((Join-Path $Root "$Name.exit"),[string]$result)
exit $result
