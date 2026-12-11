@echo off
REM Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
REM SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
REM Dashboard - 100% local
REM Mode administrateur (defaut). Mode standard : Lancer-standard.bat
REM Dashboard.exe starts only when it is at least as new as host\ and ui\ sources.
REM Newer sources start Python. If Python is missing, the exe is the fallback.
cd /d "%~dp0"
setlocal
set DASHBOARD_STANDARD=

set "ROOT=%~dp0"
set "EXE=%ROOT%Dashboard.exe"

if not exist "%EXE%" goto :run_python
if not exist "%ROOT%host\host.py" goto :run_exe
call :py_prefer
if errorlevel 1 goto :run_exe

:run_python
call :launch_python
if not errorlevel 1 exit /b 0
if exist "%EXE%" goto :run_exe
exit /b 1

:run_exe
start "" /D "%ROOT%" "%EXE%"
exit /b 0

:py_prefer
if exist "%ROOT%.venv\Scripts\python.exe" goto :py_venv
if exist "%ROOT%.venv\Scripts\pythonw.exe" goto :py_venvw
where py >nul 2>&1 && goto :py_launcher
where python >nul 2>&1 && goto :py_python
exit /b 1

:py_venv
call :py_exec "%ROOT%.venv\Scripts\python.exe"
exit /b

:py_venvw
call :py_exec "%ROOT%.venv\Scripts\pythonw.exe"
exit /b

:py_launcher
call :py_exec py -3
exit /b

:py_python
call :py_exec python
exit /b

REM Exit 0: sources are newer (or the compare script could not run). Exit 1: exe is current.
:py_exec
"%~1" %~2 "%ROOT%tools\prefer_sources.py"
if errorlevel 2 exit /b 0
if errorlevel 1 exit /b 1
exit /b 0

:launch_python
if exist "%ROOT%.venv\Scripts\pythonw.exe" (
  start "" /D "%ROOT%" "%ROOT%.venv\Scripts\pythonw.exe" "%ROOT%host\host.py"
  exit /b 0
)
where pythonw >nul 2>&1
if %ERRORLEVEL%==0 (
  start "" /D "%ROOT%" pythonw "%ROOT%host\host.py"
  exit /b 0
)
where py >nul 2>&1
if %ERRORLEVEL%==0 (
  start "" /D "%ROOT%" py -3w "%ROOT%host\host.py"
  exit /b 0
)
exit /b 1
