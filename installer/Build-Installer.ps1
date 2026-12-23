#Requires -Version 5.1
# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
<#
.SYNOPSIS
  Build <App>-Setup-<version>.exe from an app's PyInstaller output with Inno Setup 6.

.DESCRIPTION
  Shared installer kit, next to app.iss and prereq-webview2.iss: edit the kit, not an
  app's copy. App-local settings live in installer/installer.json (see installer.example.json
  in the kit).

  Steps: find ISCC.exe -> read installer.json -> read version (VERSION or
  version.json) -> stage PyInstaller output + extra files into build/installer/stage
  -> write build/installer/params.iss -> ISCC app.iss -> dist/<App>-Setup-<version>.exe

  Run the PyInstaller build first (Build.cmd); this script does not build Python.

.PARAMETER AppRoot
  App folder. Default: parent of this script's folder (<App>/installer/..).
.PARAMETER Config
  installer.json path. Default: <AppRoot>/installer/installer.json
.PARAMETER Version
  Override the version read from VERSION / version.json.
.PARAMETER IsccPath
  Explicit path to ISCC.exe (else $env:ISCC, PATH, registry, default folders).
.PARAMETER StageOnly
  Stage files and write params.iss, print the ISCC command, do not compile.
.PARAMETER TestBuild
  Build the "<App> (Test)" variant of an administrator app, installed next to the public one:
  own name, own testAppId, a test-build.json marker next to the exe (the app then keeps its
  settings apart). Everything goes to build/installer-test, never to dist.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File installer\Build-Installer.ps1
#>
param(
  [string]$AppRoot = "",
  [string]$Config = "",
  [string]$Version = "",
  [string]$IsccPath = "",
  [switch]$StageOnly,
  [switch]$TestBuild
)

$ErrorActionPreference = "Stop"

function Write-Step([string]$msg) { Write-Host "[installer] $msg" }

function Find-Iscc([string]$explicit) {
  $cands = [System.Collections.Generic.List[string]]::new()
  if ($explicit) { $cands.Add($explicit) }
  if ($env:ISCC) { $cands.Add($env:ISCC) }
  $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
  if ($cmd) { $cands.Add($cmd.Source) }
  $keys = @(
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1'
  )
  foreach ($k in $keys) {
    if (Test-Path -LiteralPath $k) {
      $loc = (Get-ItemProperty -LiteralPath $k -ErrorAction SilentlyContinue).InstallLocation
      if ($loc) { $cands.Add((Join-Path $loc 'ISCC.exe')) }
    }
  }
  foreach ($base in @(${env:ProgramFiles(x86)}, $env:ProgramFiles, (Join-Path $env:LOCALAPPDATA 'Programs'))) {
    if ($base) { $cands.Add((Join-Path $base 'Inno Setup 6\ISCC.exe')) }
  }
  foreach ($c in $cands) {
    if ($c -and (Test-Path -LiteralPath $c -PathType Leaf)) { return (Resolve-Path -LiteralPath $c).Path }
  }
  return $null
}

function Get-AppVersion([string]$root) {
  $vf = Join-Path $root 'VERSION'
  if (Test-Path -LiteralPath $vf) {
    $v = (Get-Content -LiteralPath $vf -Raw).Trim().TrimStart([char]0xFEFF)
    if ($v) { return $v }
  }
  $vj = Join-Path $root 'version.json'
  if (Test-Path -LiteralPath $vj) {
    $j = Get-Content -LiteralPath $vj -Raw | ConvertFrom-Json
    foreach ($p in 'version', 'suiteVersion', 'tag') {
      if ($j.PSObject.Properties[$p] -and $j.$p) { return [string]$j.$p }
    }
  }
  throw "No version found: add VERSION or version.json (version/suiteVersion/tag) in $root, or pass -Version."
}

function Get-Prop($obj, [string]$name, $default) {
  if ($obj -and $obj.PSObject.Properties[$name] -and $null -ne $obj.$name -and "$($obj.$name)" -ne '') { return $obj.$name }
  return $default
}

function Resolve-AppPath([string]$root, [string]$rel, [string]$what) {
  $p = if ([IO.Path]::IsPathRooted($rel)) { $rel } else { Join-Path $root $rel }
  if (-not (Test-Path -LiteralPath $p)) { throw "$what not found: $p" }
  return (Resolve-Path -LiteralPath $p).Path
}

function Assert-IssSafe([string]$name, [string]$value) {
  if ($value -match '["\r\n]') { throw "installer value '$name' must not contain double quotes or newlines: $value" }
}

# ---- locate app + config --------------------------------------------------------
$scriptDir = $PSScriptRoot
if (-not $AppRoot) { $AppRoot = Split-Path $scriptDir -Parent }
$AppRoot = (Resolve-Path -LiteralPath $AppRoot).Path
if (-not $Config) { $Config = Join-Path $AppRoot 'installer\installer.json' }
if (-not (Test-Path -LiteralPath $Config)) {
  throw "Missing $Config."
}
$cfg = Get-Content -LiteralPath $Config -Raw -Encoding UTF8 | ConvertFrom-Json

$issMain = Join-Path $scriptDir 'app.iss'
if (-not (Test-Path -LiteralPath $issMain)) { throw "Missing $issMain." }

# ---- ISCC ---------------------------------------------------------------------------
$iscc = Find-Iscc $IsccPath
if (-not $iscc -and -not $StageOnly) {
  Write-Host ""
  Write-Host "ISCC.exe (Inno Setup 6) introuvable / not found." -ForegroundColor Red
  Write-Host "Installez-le puis relancez / Install it, then run again:" -ForegroundColor Yellow
  Write-Host "    winget install JRSoftware.InnoSetup" -ForegroundColor Yellow
  Write-Host "(ou passez -IsccPath C:\...\ISCC.exe / or set `$env:ISCC)"
  exit 2
}

# ---- settings --------------------------------------------------------------------
$appName = [string](Get-Prop $cfg 'appName' '')
if (-not $appName) { throw "installer.json: appName is required" }
$guid = ([string](Get-Prop $cfg 'appId' '')).Trim().Trim('{', '}')
if ($guid -notmatch '^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$' -or $guid -eq '00000000-0000-0000-0000-000000000000') {
  throw "installer.json: appId must be a real GUID (generate once with [guid]::NewGuid() and keep it forever)."
}
$exeName = [string](Get-Prop $cfg 'exeName' "$appName.exe")
$setupName = $appName
if ($TestBuild) {
  # The public appId stays as it is: the variant has its own, just as permanent.
  $testGuid = ([string](Get-Prop $cfg 'testAppId' '')).Trim().Trim('{', '}')
  if ($testGuid -notmatch '^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$' -or $testGuid -eq '00000000-0000-0000-0000-000000000000') {
    throw "installer.json: -TestBuild needs testAppId, a real GUID (generate once with [guid]::NewGuid() and keep it forever)."
  }
  if ($testGuid -eq $guid) { throw "installer.json: testAppId must differ from appId, or the test build would replace the public app." }
  if ([string](Get-Prop $cfg 'privileges' 'lowest') -ne 'admin') { throw "-TestBuild is only for administrator apps (privileges 'admin')." }
  $guid = $testGuid
  $setupName = "$appName-Test"
}
$layout = ([string](Get-Prop $cfg 'layout' 'onefile')).ToLowerInvariant()
if ($layout -notin 'onefile', 'onedir') { throw "installer.json: layout must be 'onefile' or 'onedir'" }
$defaultSource = if ($layout -eq 'onefile') { "dist/$exeName" } else { "dist/$appName" }
$source = Resolve-AppPath $AppRoot ([string](Get-Prop $cfg 'source' $defaultSource)) 'PyInstaller output (run Build.cmd first)'
$icon = Resolve-AppPath $AppRoot ([string](Get-Prop $cfg 'icon' 'brand-icon.ico')) 'icon'
$privileges = ([string](Get-Prop $cfg 'privileges' 'lowest')).ToLowerInvariant()
if ($privileges -notin 'lowest', 'admin') { throw "installer.json: privileges must be 'lowest' or 'admin'" }
$url = [string](Get-Prop $cfg 'url' '')
$publisher = [string](Get-Prop $cfg 'publisher' 'Mr-Aurevo-X')
$prereq = Get-Prop $cfg 'prerequisites' $null
$webview2 = [bool](Get-Prop $prereq 'webview2' $false)

if (-not $Version) { $Version = Get-AppVersion $AppRoot }
$Version = $Version.Trim().TrimStart('v', 'V')
$vm = [regex]::Match($Version, '^\d+(\.\d+){0,3}')
if (-not $vm.Success) { throw "Unsupported version '$Version' (expected 1.2.3[-suffix])" }
$numParts = @($vm.Value.Split('.'))
while ($numParts.Count -lt 4) { $numParts += '0' }
$versionNumeric = ($numParts[0..3] -join '.')

# ---- staging ---------------------------------------------------------------------
$workDir = Join-Path $AppRoot $(if ($TestBuild) { 'build\installer-test' } else { 'build\installer' })
$stage = Join-Path $workDir 'stage'
if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null

if ($layout -eq 'onefile') {
  if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "onefile source must be an .exe: $source" }
  Copy-Item -LiteralPath $source -Destination (Join-Path $stage $exeName) -Force
} else {
  if (-not (Test-Path -LiteralPath $source -PathType Container)) { throw "onedir source must be a folder: $source" }
  Copy-Item -Path (Join-Path $source '*') -Destination $stage -Recurse -Force
  if (-not (Test-Path -LiteralPath (Join-Path $stage $exeName))) { throw "$exeName not found in onedir output $source" }
}
foreach ($rel in @(Get-Prop $cfg 'extraFiles' @())) {
  if (-not $rel) { continue }
  $p = if ([IO.Path]::IsPathRooted($rel)) { $rel } else { Join-Path $AppRoot $rel }
  if (Test-Path -LiteralPath $p) {
    Copy-Item -LiteralPath $p -Destination $stage -Recurse -Force
  } else {
    Write-Warning "extraFiles: $rel not found, skipped"
  }
}

if ($TestBuild) {
  $marker = [ordered]@{ app = $appName; version = $Version } | ConvertTo-Json -Compress
  [IO.File]::WriteAllText((Join-Path $stage 'test-build.json'), $marker, (New-Object System.Text.UTF8Encoding($false)))
  $appName = "$appName (Test)"
}

$outDir = if ($TestBuild) { Join-Path $workDir 'out' } else { Join-Path $AppRoot 'dist' }
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$outBase = "$setupName-Setup-$Version"

# ---- params.iss -------------------------------------------------------------------
$defs = [ordered]@{
  AppName           = $appName
  AppGuid           = $guid
  AppVersion        = $Version
  AppVersionNumeric = $versionNumeric
  Publisher         = $publisher
  ExeName           = $exeName
  IconFile          = $icon
  StageDir          = $stage
  OutputDir         = $outDir
  OutputBaseName    = $outBase
  Privileges        = $privileges
}
if ($url) { $defs.AppUrl = $url }
$lic = [string](Get-Prop $cfg 'licenseFile' '')
if ($lic) { $defs.LicenseFile = Resolve-AppPath $AppRoot $lic 'licenseFile' }
$bs = [string](Get-Prop $cfg 'webview2Bootstrapper' '')
if ($webview2 -and $bs) { $defs.WebView2Bootstrapper = Resolve-AppPath $AppRoot $bs 'webview2Bootstrapper' }
$custom = [string](Get-Prop $cfg 'customIss' '')
if ($custom) { $defs.CustomIss = Resolve-AppPath $AppRoot $custom 'customIss' }

# installDelete: paths relative to {app} (wildcards allowed) removed before files are copied,
# e.g. leftovers of an older layout. uninstallDelete: same, removed on uninstall, e.g. data the
# app writes in {app} itself. Kept inside {app}: no rooted paths, no '..', not just '*'.
$delFile = Join-Path $workDir 'installdelete.iss'
if (Test-Path -LiteralPath $delFile) { Remove-Item -LiteralPath $delFile -Force }
$delLines = [System.Collections.Generic.List[string]]::new()
foreach ($key in 'installDelete', 'uninstallDelete') {
  $delEntries = @(@(Get-Prop $cfg $key @()) | Where-Object { $_ })
  if ($delEntries.Count -eq 0) { continue }
  if ($delLines.Count -eq 0) { $delLines.Add('; GENERATED by Build-Installer.ps1 from installer.json "installDelete" / "uninstallDelete" - do not edit') }
  $delLines.Add($(if ($key -eq 'installDelete') { '[InstallDelete]' } else { '[UninstallDelete]' }))
  foreach ($e in $delEntries) {
    $rel = ([string]$e).Trim().Replace('/', '\').Trim('\')
    Assert-IssSafe $key $rel
    if (-not $rel -or [IO.Path]::IsPathRooted($rel) -or $rel -match '(^|\\)\.\.(\\|$)' -or $rel -match '[{}]' -or $rel -match '^[*?.\\]+$') {
      throw "installer.json: invalid $key entry '$e' (relative path inside {app}, no '..', no braces, not only wildcards)"
    }
    $delLines.Add(('Type: filesandordirs; Name: "{{app}}\{0}"' -f $rel))
  }
}
if ($delLines.Count -gt 0) {
  New-Item -ItemType Directory -Force -Path $workDir | Out-Null
  [IO.File]::WriteAllText($delFile, (($delLines -join "`r`n") + "`r`n"), (New-Object System.Text.UTF8Encoding($true)))
  $defs.InstallDeleteIss = $delFile
}

$lines = [System.Collections.Generic.List[string]]::new()
$lines.Add('; GENERATED by Build-Installer.ps1 - do not edit')
$lines.Add('#pragma parseroption -p+')
foreach ($k in $defs.Keys) {
  Assert-IssSafe $k $defs[$k]
  $lines.Add(('#define {0} "{1}"' -f $k, $defs[$k]))
}
$lines.Add(('#define PrereqWebView2 {0}' -f [int]$webview2))
$lines.Add(('#define DesktopIconChecked {0}' -f [int][bool](Get-Prop $cfg 'desktopIconChecked' $false)))
$lines.Add(('#define RunAfterInstall {0}' -f [int][bool](Get-Prop $cfg 'runAfterInstall' $true)))
$lines.Add(('#define CloseRunningApp {0}' -f [int][bool](Get-Prop $cfg 'closeRunningApp' $false)))
if ($TestBuild) { $lines.Add('#define TestBuild 1') }
$paramsFile = Join-Path $workDir 'params.iss'
[IO.File]::WriteAllText($paramsFile, (($lines -join "`r`n") + "`r`n"), (New-Object System.Text.UTF8Encoding($true)))

Write-Step ("{0} {1}  layout={2}  privileges={3}  webview2={4}" -f $appName, $Version, $layout, $privileges, $webview2)
Write-Step "stage  : $stage"
Write-Step "params : $paramsFile"

$isccArgs = @('/Qp', "/DParamsFile=$paramsFile", $issMain)
if ($StageOnly) {
  Write-Step ("StageOnly: ISCC {0}" -f ($isccArgs -join ' '))
  if (-not $iscc) { Write-Warning "ISCC.exe not found: winget install JRSoftware.InnoSetup" }
  exit 0
}

# ---- compile ---------------------------------------------------------------------
Write-Step "ISCC   : $iscc"
& $iscc @isccArgs
if ($LASTEXITCODE -ne 0) { throw "ISCC failed with exit code $LASTEXITCODE" }

$setup = Join-Path $outDir "$outBase.exe"
if (-not (Test-Path -LiteralPath $setup)) { throw "ISCC succeeded but $setup is missing" }
$item = Get-Item -LiteralPath $setup
$hash = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash
Write-Host ""
Write-Host ("OK: {0}  ({1:N1} MB)" -f $item.FullName, ($item.Length / 1MB)) -ForegroundColor Green
Write-Host "SHA256: $hash"
