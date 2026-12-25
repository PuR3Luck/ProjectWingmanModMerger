@echo off
setlocal
cd /d "%~dp0"
set "RUNTIME=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%RUNTIME%" (
  "%RUNTIME%" editor.py
) else (
  where py >nul 2>&1
  if errorlevel 1 (
    python editor.py
  ) else (
    py -3 editor.py
  )
)
if errorlevel 1 pause

