@echo off
REM (c) 2026 Mr-Aurevo-X - Dashboard - 100% local
cd /d "%~dp0"

if exist "%~dp0Dashboard.exe" (
  start "" /D "%~dp0" "%~dp0Dashboard.exe"
  exit /b 0
)
if exist "%~dp0.venv\Scripts\pythonw.exe" (
  start "" /D "%~dp0" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0host\host.py"
  exit /b 0
)
where pythonw >nul 2>&1
if %ERRORLEVEL%==0 (
  start "" /D "%~dp0" pythonw "%~dp0host\host.py"
  exit /b 0
)
where py >nul 2>&1
if %ERRORLEVEL%==0 (
  start "" /D "%~dp0" py -3w "%~dp0host\host.py"
  exit /b 0
)
exit /b 1
