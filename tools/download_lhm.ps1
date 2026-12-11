# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Fetch LibreHardwareMonitor v0.9.6 into bin\ and verify every pinned DLL.
# Hashes live in lhm-hashes.txt. A match skips the download. A mismatch deletes
# the bad copy and downloads again. ASCII only: Windows PowerShell 5 reads this
# file as ANSI when it has no BOM.
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$Bin = Join-Path $Root 'bin'
$HashFile = Join-Path $PSScriptRoot 'lhm-hashes.txt'
$Url = 'https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/download/v0.9.6/LibreHardwareMonitor.zip'
$MaxZipBytes = 80MB

function Read-Expected {
    if (-not (Test-Path -LiteralPath $HashFile -PathType Leaf)) {
        throw "missing hash list: $HashFile"
    }
    $map = @{}
    foreach ($line in Get-Content -LiteralPath $HashFile) {
        $text = $line.Trim()
        if (-not $text -or $text.StartsWith('#')) { continue }
        $parts = $text -split '\s+', 2
        if ($parts.Count -ne 2 -or $parts[1] -notmatch '^[0-9A-Fa-f]{64}$') {
            throw "invalid hash line: $text"
        }
        $map[$parts[0]] = $parts[1].ToUpperInvariant()
    }
    if ($map.Count -eq 0) { throw 'hash list is empty' }
    return $map
}

function Get-PinnedHash([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToUpperInvariant()
}

function Test-AllMatch($Expected) {
    foreach ($name in $Expected.Keys) {
        $path = Join-Path $Bin $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
        if ((Get-PinnedHash $path) -ne $Expected[$name]) { return $false }
    }
    return $true
}

function Remove-Mismatched($Expected) {
    foreach ($name in $Expected.Keys) {
        $path = Join-Path $Bin $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
        if ((Get-PinnedHash $path) -ne $Expected[$name]) {
            Remove-Item -LiteralPath $path -Force
            Write-Host "removed mismatched DLL: $name"
        }
    }
}

function Install-FromZip($Expected) {
    $zip = Join-Path $env:TEMP 'lhm-dashboard.zip'
    $dest = Join-Path $env:TEMP 'lhm-dashboard-extract'
    if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
    Write-Host 'Downloading LibreHardwareMonitor v0.9.6...'
    Invoke-WebRequest -Uri $Url -OutFile $zip -UseBasicParsing
    $zipItem = Get-Item -LiteralPath $zip
    if ($zipItem.Length -le 0 -or $zipItem.Length -gt $MaxZipBytes) {
        Remove-Item -LiteralPath $zip -Force
        throw 'downloaded archive has an unexpected size'
    }
    Expand-Archive -LiteralPath $zip -DestinationPath $dest -Force
    $missing = @()
    foreach ($name in $Expected.Keys) {
        $found = Get-ChildItem -LiteralPath $dest -Recurse -Filter $name -File |
            Sort-Object { $_.FullName.Length } |
            Select-Object -First 1
        if (-not $found) {
            $missing += $name
            continue
        }
        Copy-Item -LiteralPath $found.FullName -Destination (Join-Path $Bin $name) -Force
    }
    Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $dest -Recurse -Force -ErrorAction SilentlyContinue
    if ($missing.Count -gt 0) {
        throw ("DLL missing from archive: " + ($missing -join ', '))
    }
}

$expected = Read-Expected
New-Item -ItemType Directory -Force -Path $Bin | Out-Null
if (Test-AllMatch $expected) {
    Write-Host "LHM DLLs verified ($($expected.Count)): $Bin"
    exit 0
}

Remove-Mismatched $expected
Install-FromZip $expected
if (-not (Test-AllMatch $expected)) {
    Remove-Mismatched $expected
    throw 'SHA-256 mismatch'
}
Write-Host "OK $Bin ($($expected.Count) DLLs)"
exit 0
