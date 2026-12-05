[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = "Medium")]
param(
    [string]$InstallRoot = (Join-Path $env:LOCALAPPDATA "Programs\PI2X")
)

$ErrorActionPreference = "Stop"
$BinPath = Join-Path $InstallRoot "bin"
$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
$RemainingEntries = @($UserPath -split ";" | Where-Object {
    $_ -and $_.TrimEnd("\") -ine $BinPath.TrimEnd("\")
})

if ($PSCmdlet.ShouldProcess($InstallRoot, "Remove PI²: X installation and user PATH entry")) {
    [Environment]::SetEnvironmentVariable("Path", ($RemainingEntries -join ";"), "User")
    if (Test-Path $InstallRoot) {
        Remove-Item -LiteralPath $InstallRoot -Recurse -Force
    }
}

Write-Host "PI²: X was removed. Open a new terminal for the PATH change to take effect."
