@echo off
REM Copyright (C) 2026 Mr-Aurevo-X
REM SPDX-License-Identifier: GPL-3.0-or-later
REM Dashboard - 100% local
cd /d "%~dp0"
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean Dashboard.spec
) else (
  python -m PyInstaller --noconfirm --clean Dashboard.spec
)
REM onedir build: dist\Dashboard\Dashboard.exe and its dist\Dashboard\_internal folder.
if exist "dist\Dashboard\Dashboard.exe" (
  echo OK: dist\Dashboard\Dashboard.exe
) else (
  echo Build failed.
  exit /b 1
)
REM Optional: "Build.cmd setup" also builds dist\Dashboard-Setup-<version>.exe (Inno Setup 6) and dist\Dashboard.zip
REM (one Dashboard folder: the program, _internal, README.txt and the license files).
if /i "%~1"=="setup" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\Build-Installer.ps1"
  if errorlevel 1 exit /b 1
  if exist "build\zip" rmdir /s /q "build\zip"
  mkdir "build\zip\Dashboard"
  xcopy /e /i /q /y "dist\Dashboard" "build\zip\Dashboard" >nul
  if errorlevel 1 exit /b 1
  copy /Y "LICENSE" "build\zip\Dashboard\LICENSE" >nul
  copy /Y "NOTICE" "build\zip\Dashboard\NOTICE" >nul
  copy /Y "THIRD_PARTY_NOTICES.md" "build\zip\Dashboard\THIRD_PARTY_NOTICES.md" >nul
  copy /Y "packaging\README.txt" "build\zip\Dashboard\README.txt" >nul
  if exist "dist\Dashboard.zip" del /q "dist\Dashboard.zip"
  REM ZipFile with the UseBackslash switch off, not Compress-Archive: Windows PowerShell 5.1
  REM would write "\" in the entry names, which other tools do not read as folders.
  powershell -NoProfile -Command "[AppContext]::SetSwitch('Switch.System.IO.Compression.ZipFile.UseBackslash', $false); Add-Type -AssemblyName System.IO.Compression.FileSystem; [IO.Compression.ZipFile]::CreateFromDirectory('%~dp0build\zip\Dashboard', '%~dp0dist\Dashboard.zip', 'Optimal', $true)"
  if errorlevel 1 exit /b 1
)
