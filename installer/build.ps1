# Builds Tally with PyInstaller and wraps it in an installer with Inno Setup 6.
# Usage:  .\installer\build.ps1 -Version 1.2.3          (app + installer)
#         .\installer\build.ps1 -Version 1.2.3 -Stage app   (only the app, no Inno Setup needed)
# Needs Python 3.10+ with the packages in requirements-build.txt, and Inno Setup 6 for the installer:
#   pip install -r requirements-build.txt
#   winget install JRSoftware.InnoSetup
param(
    [string]$Version = '0.0.0',
    [ValidateSet('all', 'app', 'installer')][string]$Stage = 'all',
    [string]$Iscc
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$Version = $Version.TrimStart('v')
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "Not a version: $Version (expected X.Y.Z)" }
$out = Join-Path $root 'publish\app-x64'
$work = Join-Path $root 'build'

if ($Stage -ne 'installer') {
    # Version shown in the app and in the exe's file properties.
    # WriteAllText: no BOM on Windows PowerShell 5 either.
    [IO.File]::WriteAllText((Join-Path $root 'src\_version.py'), "VERSION = `"$Version`"`n")
    $parts = ($Version.Split('.') + '0') -join ', '
    New-Item -ItemType Directory -Force $work | Out-Null
    $versionFile = Join-Path $work 'version-info.txt'
    [IO.File]::WriteAllText($versionFile, @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($parts), prodvers=($parts)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Yurcek'),
      StringStruct('FileDescription', 'Tally'),
      StringStruct('FileVersion', '$Version'),
      StringStruct('InternalName', 'Tally'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', 'Tally.exe'),
      StringStruct('ProductName', 'Tally'),
      StringStruct('ProductVersion', '$Version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@)

    if (Test-Path $out) { Remove-Item $out -Recurse -Force }
    $src = Join-Path $root 'src'
    $ErrorActionPreference = 'Continue'  # PyInstaller logs to stderr; Windows PowerShell 5 would stop on it
    python -m PyInstaller --noconfirm --clean --windowed --name Tally `
        --icon (Join-Path $src 'assets\Tally.ico') `
        --add-data "$(Join-Path $src 'lang');lang" `
        --add-data "$(Join-Path $src 'assets');assets" `
        --version-file $versionFile `
        --distpath $out --workpath (Join-Path $work 'pyinstaller') --specpath $work `
        (Join-Path $src 'tally.py')
    $ErrorActionPreference = 'Stop'
    if ($LASTEXITCODE) { throw 'PyInstaller failed' }
    Write-Host "App: $out\Tally\Tally.exe"
}

if ($Stage -ne 'app') {
    if (-not $Iscc) {
        $Iscc = @(
            (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source,
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
            "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
        ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    }
    if (-not $Iscc) { throw 'Inno Setup 6 not found: winget install JRSoftware.InnoSetup' }
    if (-not (Test-Path "$out\Tally\Tally.exe")) { throw "Missing $out\Tally\Tally.exe: run -Stage app first" }
    & $Iscc "/DAppVersion=$Version" (Join-Path $PSScriptRoot 'Tally.iss')
    if ($LASTEXITCODE) { throw 'Inno Setup failed' }
    Write-Host "Installer: $(Join-Path $root "publish\installer\Tally-Setup-$Version-x64.exe")"
}
