# CLOUD DRIVE installer for Windows 10/11. Run in an elevated PowerShell:
#   iwr https://raw.githubusercontent.com/nadeemmhdm/cloud-drive/main/install.ps1 -OutFile install.ps1
#   notepad install.ps1 ; powershell -ExecutionPolicy Bypass -File .\install.ps1
$ErrorActionPreference = "Stop"
$repo = if ($env:CLOUDDRIVE_REPO) { $env:CLOUDDRIVE_REPO } else { "nadeemmhdm/cloud-drive" }
$ref = if ($env:CLOUDDRIVE_REF) { $env:CLOUDDRIVE_REF } else { "main" }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Open PowerShell with 'Run as administrator' and try again." }

function Find-Python {
    foreach ($c in @("$env:ProgramFiles\Python313\python.exe", "$env:ProgramFiles\Python312\python.exe", "$env:ProgramFiles\Python311\python.exe", "$env:ProgramFiles\Python310\python.exe")) {
        if (Test-Path $c) { return $c }
    }
    return $null
}
$python = Find-Python
if (-not $python) {
    Write-Host "Python 3 for all users is required and will be installed with winget."
    if ((Read-Host "Continue? [y/N]") -notmatch '^[Yy]') { throw "Cancelled." }
    winget install -e --id Python.Python.3.12 --scope machine --accept-package-agreements --accept-source-agreements
    $python = Find-Python
    if (-not $python) { throw "Python was not found. Install it 'for all users' from python.org and run again." }
}

$tmp = $null
if ($PSScriptRoot -and (Test-Path "$PSScriptRoot\cli\clouddrive.py")) { $src = $PSScriptRoot }
else {
    $tmp = Join-Path $env:TEMP ("clouddrive-" + [guid]::NewGuid())
    New-Item -ItemType Directory $tmp | Out-Null
    Write-Host "Downloading $repo ($ref)..."
    Invoke-WebRequest "https://codeload.github.com/$repo/zip/$ref" -OutFile "$tmp\src.zip" -UseBasicParsing
    if ($env:CLOUDDRIVE_SHA256 -and (Get-FileHash "$tmp\src.zip").Hash -ne $env:CLOUDDRIVE_SHA256) { throw "Checksum mismatch." }
    Expand-Archive "$tmp\src.zip" "$tmp\src"
    $src = (Get-ChildItem "$tmp\src" | Select-Object -First 1).FullName
}
try {
    $extra = @(); if (Test-Path "$src\wheelhouse") { $extra = @("--wheelhouse", "$src\wheelhouse") }
    & $python -I "$src\cli\clouddrive.py" install @extra @args
    if ($LASTEXITCODE) { throw "Installation failed." }
} finally { if ($tmp) { Remove-Item -Recurse -Force $tmp } }
