param([Parameter(Mandatory=$true)][string]$Root)
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$source = Join-Path $Root "harvester-formats-fixed-build-04\source"
$python = Join-Path $source ".venv\Scripts\python.exe"
Set-Location $source
$ErrorActionPreference = "Continue"
& $python -m unittest tests.test_foxicmp_windows.WindowsSecurityTests.test_native_hidden_window_recovery_is_pid_scoped_and_idempotent *> (Join-Path $Root "native-window-regression-02.log")
$result = $LASTEXITCODE
[IO.File]::WriteAllText((Join-Path $Root "native-window-regression-02.exit"), [string]$result)
exit $result
