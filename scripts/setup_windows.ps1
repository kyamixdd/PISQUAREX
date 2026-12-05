[CmdletBinding()]
param(
    [string]$ProjectRoot,
    [string]$InstallRoot,
    [switch]$NonInteractive,
    [switch]$ValidateOnly
)

$ErrorActionPreference = "Stop"

if (-not $ProjectRoot) {
    $bundledProject = Join-Path $PSScriptRoot "project"
    if (Test-Path (Join-Path $bundledProject "pyproject.toml")) {
        $ProjectRoot = $bundledProject
    } else {
        $ProjectRoot = Join-Path $PSScriptRoot ".."
    }
}
$ProjectRoot = (Resolve-Path $ProjectRoot).Path

function Read-YesNo {
    param([string]$Prompt, [bool]$DefaultYes = $false)
    if ($NonInteractive) { return $DefaultYes }
    $suffix = if ($DefaultYes) { "[Y/n]" } else { "[y/N]" }
    $answer = Read-Host "$Prompt $suffix"
    if ([string]::IsNullOrWhiteSpace($answer)) { return $DefaultYes }
    return $answer.Trim() -match "^(?i:y|yes)$"
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code ${LASTEXITCODE}: $Executable $($Arguments -join ' ')"
    }
}

function Find-VSCodeCli {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Microsoft VS Code\bin\code.cmd"),
        (Join-Path $env:ProgramFiles "Microsoft VS Code\bin\code.cmd")
    )
    $programFilesX86 = [Environment]::GetEnvironmentVariable("ProgramFiles(x86)")
    if ($programFilesX86) {
        $candidates += Join-Path $programFilesX86 "Microsoft VS Code\bin\code.cmd"
    }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path $candidate)) { return $candidate }
    }
    $commands = Get-Command code.cmd, code.exe -All -ErrorAction SilentlyContinue
    foreach ($command in $commands) {
        if ($command.Source -like "*Microsoft VS Code*") { return $command.Source }
    }
    return $null
}

function Refresh-ProcessPath {
    $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machinePath;$userPath"
}

function Test-VSCodeBridgeConfig {
    $configRoot = if ($env:APPDATA) {
        Join-Path $env:APPDATA "PI2X"
    } else {
        Join-Path $HOME ".pi2x"
    }
    $configPath = Join-Path $configRoot "vscode-model-bridge.json"
    if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) { return $false }
    try {
        $config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
        $port = 0
        return (
            $config.host -in @("127.0.0.1", "::1", "localhost") -and
            [int]::TryParse([string]$config.port, [ref]$port) -and
            $port -ge 1 -and $port -le 65535 -and
            $config.token -is [string] -and $config.token.Length -ge 32
        ) -and (Test-VSCodeBridgeEndpoint $config.host $port $config.token)
    } catch {
        return $false
    }
}

function Test-VSCodeBridgeEndpoint {
    param([string]$HostName, [int]$Port, [string]$Token)
    $addressHost = if ($HostName -eq "::1") { "[$HostName]" } else { $HostName }
    try {
        $response = Invoke-WebRequest `
            -Uri "http://${addressHost}:$Port/v1/models" `
            -Headers @{ Authorization = "Bearer $Token" } `
            -UseBasicParsing -TimeoutSec 2
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

$logPath = Join-Path $env:TEMP ("PI2X-Setup-{0}.log" -f (Get-Date -Format "yyyyMMdd-HHmmss"))
Start-Transcript -Path $logPath -Force | Out-Null
try {
    Write-Host "PI2X Setup" -ForegroundColor Cyan
    Write-Host "Project payload: $ProjectRoot"

    $packageManifest = Get-Content -LiteralPath (Join-Path $ProjectRoot "vscode-extension\package.json") -Raw | ConvertFrom-Json
    if ($packageManifest.name -ne "pi2x-ide-model-bridge" -or $packageManifest.publisher -ne "pi2x") {
        throw "The VS Code extension manifest does not match the PI²: X extension identity."
    }
    $vsix = Get-ChildItem -LiteralPath $ProjectRoot -Filter "pi2x*Model Bridge*.vsix" -File | Select-Object -First 1
    if (-not $vsix) { throw "The bundled PI²: X VS Code extension package was not found." }
    if ($ValidateOnly) {
        Write-Host "Preflight passed: package metadata and VSIX are present."
        exit 0
    }

    if (-not $InstallRoot) {
        $InstallRoot = Join-Path $env:LOCALAPPDATA "Programs\PI2X"
    }
    if (-not $NonInteractive) {
        $requestedRoot = Read-Host "Install folder [$InstallRoot]"
        if (-not [string]::IsNullOrWhiteSpace($requestedRoot)) {
            $InstallRoot = $requestedRoot.Trim().Trim('"')
        }
    }
    $InstallRoot = [System.IO.Path]::GetFullPath($InstallRoot)
    New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null

    $pythonCommand = Get-Command py.exe -ErrorAction SilentlyContinue
    $pythonArgs = @("-3")
    if (-not $pythonCommand) {
        $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
        $pythonArgs = @()
    }
    if (-not $pythonCommand) {
        $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
        if (-not $winget -or -not (Read-YesNo "Python 3.11+ was not found. Install Python 3.12 with winget?" $true)) {
            throw "Python 3.11 or newer is required. Install it, then rerun PI2X-Setup.exe."
        }
        Invoke-Checked $winget.Source @(
            "install", "--id", "Python.Python.3.12", "--exact", "--scope", "user",
            "--accept-package-agreements", "--accept-source-agreements"
        )
        Refresh-ProcessPath
        $pythonCommand = Get-Command py.exe -ErrorAction SilentlyContinue
        $pythonArgs = @("-3")
        if (-not $pythonCommand) {
            $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
            $pythonArgs = @()
        }
        if (-not $pythonCommand) { throw "Python installation completed but no Python launcher was found." }
    }

    $pythonVersion = & $pythonCommand.Source @pythonArgs -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    if ($LASTEXITCODE -ne 0 -or [version]$pythonVersion -lt [version]"3.11") {
        throw "Python 3.11 or newer is required; found '$pythonVersion'."
    }
    Write-Host "Using Python $pythonVersion."

    $sourcePath = Join-Path $InstallRoot "source\1.0.0"
    New-Item -ItemType Directory -Force -Path $sourcePath | Out-Null
    Get-ChildItem -LiteralPath $ProjectRoot -Force | Where-Object {
        $_.Name -notin @(".git", ".venv", ".pi2x", "build", "dist", "__pycache__", ".pytest_cache", ".ruff_cache")
    } | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $sourcePath -Recurse -Force
    }

    $optionalExtras = @()
    if (Read-YesNo "Install optional browser testing support and Chromium? This downloads browser components." $false) {
        $optionalExtras += "browser"
    }
    if (Read-YesNo "Install optional desktop GUI automation dependencies?" $false) {
        $optionalExtras += "desktop"
    }
    if (Read-YesNo "Install optional external MCP JSON Schema validation?" $false) {
        $optionalExtras += "mcp-client"
    }

    $venvPath = Join-Path $InstallRoot "venv"
    $venvPython = Join-Path $venvPath "Scripts\python.exe"
    if (-not (Test-Path $venvPython)) {
        Invoke-Checked $pythonCommand.Source ($pythonArgs + @("-m", "venv", $venvPath))
    }
    $packageSpec = $sourcePath
    if ($optionalExtras.Count) {
        $extraList = $optionalExtras -join ","
        $packageSpec = "$sourcePath[$extraList]"
    }
    Invoke-Checked $venvPython @("-m", "pip", "install", "--disable-pip-version-check", "--upgrade", "--force-reinstall", $packageSpec)
    if ($optionalExtras -contains "browser") {
        Invoke-Checked $venvPython @("-m", "playwright", "install", "chromium")
    }

    $compileOutput = & $venvPython -m compileall -q (Join-Path $sourcePath "src") 2>&1
    if ($LASTEXITCODE -ne 0) { throw "Python source compilation check failed: $compileOutput" }

    $cliExe = Join-Path $venvPath "Scripts\pi2x.exe"
    if (-not (Test-Path $cliExe)) { throw "Package installation completed but pi2x.exe was not created." }
    Invoke-Checked $cliExe @("--version")
    $agentOutput = @(& $cliExe agents list)
    if ($LASTEXITCODE -ne 0 -or $agentOutput.Count -lt 62) {
        throw "PI2X agent registry smoke check failed: expected at least 62 specialists, found $($agentOutput.Count)."
    }
    Write-Host "Agent registry smoke check passed ($($agentOutput.Count) specialists)."

    $binPath = Join-Path $InstallRoot "bin"
    New-Item -ItemType Directory -Force -Path $binPath | Out-Null
    @"
@echo off
"%~dp0..\venv\Scripts\pi2x.exe" %*
"@ | Set-Content -Encoding ASCII -Path (Join-Path $binPath "pi2x.cmd")

    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $pathEntries = @($userPath -split ";" | Where-Object { $_ })
    if (-not ($pathEntries | Where-Object { $_.TrimEnd("\") -ieq $binPath.TrimEnd("\") })) {
        [Environment]::SetEnvironmentVariable("Path", (@($binPath) + $pathEntries) -join ";", "User")
    }
    if (-not (($env:Path -split ";") | Where-Object { $_.TrimEnd("\") -ieq $binPath.TrimEnd("\") })) {
        $env:Path = "$binPath;$env:Path"
    }

    $codeCli = Find-VSCodeCli
    if (-not $codeCli) {
        $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
        if ($winget -and (Read-YesNo "Microsoft VS Code was not found. Install it with winget to add the extension now?" $true)) {
            Invoke-Checked $winget.Source @(
                "install", "--id", "Microsoft.VisualStudioCode", "--exact", "--scope", "user",
                "--accept-package-agreements", "--accept-source-agreements"
            )
            Refresh-ProcessPath
            $codeCli = Find-VSCodeCli
        }
    }
    if ($codeCli) {
        $installedExtension = & $codeCli --install-extension $vsix.FullName --force
        if ($LASTEXITCODE -ne 0) { throw "VS Code extension installation failed: $installedExtension" }
        $extensions = & $codeCli --list-extensions
        if ($LASTEXITCODE -ne 0 -or $extensions -notcontains "pi2x.pi2x-ide-model-bridge") {
            throw "VS Code did not report the PI²: X extension after installation."
        }
        Write-Host "VS Code extension installed and verified."
        $bridgeReady = $false
        try {
            $null = & $codeCli --new-window 2>&1
            if ($LASTEXITCODE -eq 0) {
                $bridgeDeadline = (Get-Date).AddSeconds(30)
                do {
                    if (Test-VSCodeBridgeConfig) {
                        $bridgeReady = $true
                        break
                    }
                    Start-Sleep -Seconds 1
                } while ((Get-Date) -lt $bridgeDeadline)
            }
        } catch {
            Write-Warning "VS Code was installed, but could not be opened automatically: $_"
        }
        if ($bridgeReady) {
            Write-Host "VS Code model bridge activated and configured."
        } else {
            Write-Warning "The extension is installed. Open or reload VS Code to activate the bridge before fetching models."
        }
    } else {
        Write-Warning "VS Code was not installed. Install the extension later with: code --install-extension `"$($vsix.FullName)`""
    }

    $logDirectory = Join-Path $InstallRoot "logs"
    New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
    Copy-Item -LiteralPath $logPath -Destination (Join-Path $logDirectory "setup-latest.log") -Force
    Write-Host ""
    Write-Host "PI2X setup completed." -ForegroundColor Green
    Write-Host "Install folder: $InstallRoot"
    Write-Host "Open a new terminal and run: pi2x tui"
    if (-not $NonInteractive) { Read-Host "Press Enter to close this installer" | Out-Null }
} catch {
    Write-Error $_
    Write-Host "Setup failed. Installer log: $logPath" -ForegroundColor Red
    if (-not $NonInteractive) { Read-Host "Press Enter to close this installer" | Out-Null }
    exit 1
} finally {
    Stop-Transcript | Out-Null
}