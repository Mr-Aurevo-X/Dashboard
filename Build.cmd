@echo off
REM Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
REM SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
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
  echo OK: Dashboard.exe
) else (
  echo Build failed.
  exit /b 1
)
REM Optional: "Build.cmd setup" also builds dist\Dashboard-Setup-<version>.exe (Inno Setup 6, installer-kit)
if /i "%~1"=="setup" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\Build-Installer.ps1"
  if errorlevel 1 exit /b 1
)
