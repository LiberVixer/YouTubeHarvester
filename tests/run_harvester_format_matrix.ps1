param(
    [Parameter(Mandatory=$true)][string]$Root,
    [Parameter(Mandatory=$true)][string]$RunName,
    [string]$Cases = "",
    [ValidateSet("classic")][string]$Editions = "classic",
    [switch]$HidePlayerOnce,
    [ValidateRange(0, 3600)][int]$RequireIdleSeconds = 0
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$source = Join-Path $Root "source"
$python = Join-Path $Root "harvester-build-20261122\source\.venv\Scripts\python.exe"
$env:PYTHONUTF8 = "1"
$env:PYTHONUNBUFFERED = "1"
$env:PYTHONPATH = $source
$env:QT_QPA_PLATFORM = "windows"
$log = Join-Path $Root "$RunName.log"
if ($RequireIdleSeconds -gt 0) {
    Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class HarvesterQaIdle {
    [StructLayout(LayoutKind.Sequential)]
    struct InputInfo { public uint Size; public uint Tick; }
    [DllImport("user32.dll", SetLastError=true)]
    static extern bool GetLastInputInfo(ref InputInfo info);
    [DllImport("kernel32.dll")]
    static extern ulong GetTickCount64();
    public static double Seconds() {
        var info = new InputInfo { Size = 8 };
        if (!GetLastInputInfo(ref info)) throw new System.ComponentModel.Win32Exception();
        return unchecked((uint)GetTickCount64() - info.Tick) / 1000.0;
    }
}
'@
    $idle = [HarvesterQaIdle]::Seconds()
    @{ idleSeconds = $idle; requiredIdleSeconds = $RequireIdleSeconds; launchAllowed = ($idle -ge $RequireIdleSeconds) } |
        ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $Root "$RunName.idle.json")
    if ($idle -lt $RequireIdleSeconds) {
        [IO.File]::WriteAllText((Join-Path $Root "$RunName.exit"), "3")
        exit 3
    }
}
Set-Location $source
try {
    $extra = @()
    if ($Cases) { $extra += @("--cases", $Cases) }
    if ($HidePlayerOnce) { $extra += "--hide-player-once" }
    $ErrorActionPreference = "Continue"
    & $python "$source\tests\run_harvester_format_matrix.py" `
        --fixtures "$Root\format-fixtures-20261122" --work (Join-Path $Root $RunName) --editions $Editions @extra *> $log
    $result = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
} catch {
    $_ | Out-String | Add-Content $log
    $result = 1
}
[IO.File]::WriteAllText((Join-Path $Root "$RunName.exit"), [string]$result)
exit $result
