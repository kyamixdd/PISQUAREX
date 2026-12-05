[CmdletBinding()]
param(
    [string]$OutputPath
)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $OutputPath) {
    $OutputPath = Join-Path $ProjectRoot "dist\PI2X-Setup-1.0.0.exe"
}
$OutputPath = [System.IO.Path]::GetFullPath($OutputPath)
$compilerCandidates = @(
    (Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"),
    (Join-Path $env:WINDIR "Microsoft.NET\Framework\v4.0.30319\csc.exe")
)
$compiler = $compilerCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $compiler) { throw "The .NET Framework C# compiler was not found." }

$extensionManifest = Get-Content -LiteralPath (Join-Path $ProjectRoot "vscode-extension\package.json") -Raw | ConvertFrom-Json
if ($extensionManifest.name -ne "pi2x-ide-model-bridge" -or $extensionManifest.publisher -ne "pi2x") {
    throw "The VS Code extension manifest does not match PI²: X."
}
$vsix = Get-ChildItem -LiteralPath $ProjectRoot -Filter "pi2x*Model Bridge*.vsix" -File | Select-Object -First 1
if (-not $vsix) { throw "Build or add the PI²: X VSIX before building the setup executable." }

$stage = Join-Path $env:TEMP ("pi2x-setup-build-" + [guid]::NewGuid().ToString("N"))
$payload = Join-Path $stage "payload"
$projectPayload = Join-Path $payload "project"
New-Item -ItemType Directory -Force -Path $projectPayload | Out-Null
try {
    $excluded = @(".git", ".venv", ".pi2x", "build", "dist", "__pycache__", ".pytest_cache", ".ruff_cache")
    $files = Get-ChildItem -LiteralPath $ProjectRoot -Recurse -File -Force | Where-Object {
        $relative = $_.FullName.Substring($ProjectRoot.Length).TrimStart("\")
        $segments = $relative -split "[\\/]"
        -not ($segments | Where-Object { $_ -in $excluded })
    }
    foreach ($file in $files) {
        $relative = $file.FullName.Substring($ProjectRoot.Length).TrimStart("\")
        $destination = Join-Path $projectPayload $relative
        $parent = Split-Path -Parent $destination
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
        Copy-Item -LiteralPath $file.FullName -Destination $destination -Force
    }

    $zipPath = Join-Path $payload "project.zip"
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory(
        $projectPayload,
        $zipPath,
        [System.IO.Compression.CompressionLevel]::Optimal,
        $false
    )
    $outputDirectory = Split-Path -Parent $OutputPath
    New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null
    $bootstrap = Join-Path $PSScriptRoot "setup_bootstrap.cs"
    $setupScript = Join-Path $PSScriptRoot "setup_windows.ps1"
    if (-not (Test-Path $setupScript) -or -not (Test-Path $bootstrap)) {
        throw "The setup script or bootstrap source is missing."
    }
    $compilerOutput = & $compiler /nologo /target:exe "/out:$OutputPath" `
        "/resource:$zipPath,PI2XSetup.ProjectZip" `
        "/resource:$setupScript,PI2XSetup.SetupScript" `
        $bootstrap 2>&1
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $OutputPath)) {
        throw "C# bootstrap compilation failed: $compilerOutput"
    }
    $signature = [System.IO.File]::ReadAllBytes($OutputPath)
    if ($signature.Length -lt 2 -or $signature[0] -ne 0x4D -or $signature[1] -ne 0x5A) {
        throw "The generated setup file is not a valid Windows executable."
    }
    Write-Host "Created $OutputPath ($([math]::Round((Get-Item $OutputPath).Length / 1MB, 2)) MiB)"
} finally {
    if (Test-Path $stage) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}