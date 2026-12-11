@echo off
REM Copyright (C) 2026 Mr-Aurevo-X
REM SPDX-License-Identifier: GPL-3.0-or-later
rem Refresh the DB-IP Lite Country and ASN databases (CC BY 4.0, no key needed).
rem Overwrites data\geo (those files are committed and bundled).
setlocal
cd /d "%~dp0.."
if exist "%CD%\.venv\Scripts\python.exe" goto venv
where py >nul 2>&1
if %ERRORLEVEL%==0 goto py
python "%~dp0download_geo.py"
exit /b %ERRORLEVEL%

:venv
"%CD%\.venv\Scripts\python.exe" "%~dp0download_geo.py"
exit /b %ERRORLEVEL%

:py
py -3 "%~dp0download_geo.py"
exit /b %ERRORLEVEL%
