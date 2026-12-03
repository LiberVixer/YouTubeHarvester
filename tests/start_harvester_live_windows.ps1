param(
    [string]$Root = "$env:LOCALAPPDATA\YTD-FoxicMP-QA\20261129-021",
    [string]$Name="windows-youtube-complete-01",
    [string]$Url="https://www.youtube.com/watch?v=aqz-KE-bpKQ",
    [ValidateSet("complete","cancel","refuse-preview")][string]$Mode="complete",
    [string]$Proxy="socks5://127.0.0.1:19089",
    [string]$Rate="128K",
    [string]$AudioFormatId="140",
    [switch]$SkipStall
)
$ErrorActionPreference="Stop"
if ($Name -notmatch '^[A-Za-z0-9-]+$') { throw "Invalid QA name" }
if (Test-Path (Join-Path $Root $Name)) { throw "Existing run must not be overwritten" }
$task="YTH-FoxicMP021-$Name"
if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) { throw "QA task already exists" }
$arguments="-NoProfile -ExecutionPolicy Bypass -File `"$Root\run_harvester_live_windows.ps1`" -Root `"$Root`" -Name $Name -Url `"$Url`" -Mode $Mode -Proxy `"$Proxy`" -Rate $Rate -AudioFormatId $AudioFormatId"
if($SkipStall) {$arguments+=' -SkipStall'}
$action=New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arguments
$principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 20) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $task -Action $action -Principal $principal -Settings $settings | Out-Null
Start-ScheduledTask -TaskName $task
Write-Output $task
