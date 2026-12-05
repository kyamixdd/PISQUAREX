[CmdletBinding()]
param([string]$InstallRoot)

$ErrorActionPreference = "Stop"
$setupScript = Join-Path $PSScriptRoot "setup_windows.ps1"
if (-not (Test-Path $setupScript)) { throw "PI²: X setup script not found: $setupScript" }
$arguments = @{ ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path }
if ($InstallRoot) { $arguments.InstallRoot = $InstallRoot }
& $setupScript @arguments
exit $LASTEXITCODE
