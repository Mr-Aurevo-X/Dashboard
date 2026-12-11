@echo off
REM Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
REM SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
rem Fetch LibreHardwareMonitorLib v0.9.6 (+ dependencies) into Dashboard\bin (gitignored).
rem Every pinned DLL is SHA-256 checked on each run, including when bin\ already exists.
rem A full match skips the download. Any mismatch deletes that copy and downloads again.
setlocal
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0download_lhm.ps1"
exit /b %ERRORLEVEL%
