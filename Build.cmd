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
if exist "dist\Dashboard.exe" (
  copy /Y "dist\Dashboard.exe" "Dashboard.exe" >nul
  copy /Y "LICENSE" "dist\LICENSE" >nul
  copy /Y "NOTICE" "dist\NOTICE" >nul
  copy /Y "THIRD_PARTY_NOTICES.md" "dist\THIRD_PARTY_NOTICES.md" >nul
  copy /Y "packaging\README.txt" "dist\README.txt" >nul
  echo OK: Dashboard.exe
) else (
  echo Build failed.
  exit /b 1
)
REM Optional: "Build.cmd setup" also builds dist\Dashboard-Setup-<version>.exe (Inno Setup 6) and dist\Dashboard.zip
if /i "%~1"=="setup" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\Build-Installer.ps1"
  if errorlevel 1 exit /b 1
  powershell -NoProfile -Command "Compress-Archive -Force -DestinationPath dist\Dashboard.zip -Path dist\Dashboard.exe,dist\README.txt,dist\LICENSE,dist\NOTICE,dist\THIRD_PARTY_NOTICES.md"
  if errorlevel 1 exit /b 1
)
