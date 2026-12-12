@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "NoDefaultCurrentDirectoryInExePath=1"
for %%P in ("py.exe -3" "python.exe" "python3.exe") do (
    %%~P -I -B -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>&1
    if not errorlevel 1 (
        set "runner=%%~P"
        goto :start
    )
)
echo Cannot find Python 3.8 or newer. Check py or python on PATH.
goto :failed

:start
%runner% -I -B "%~dp0install.py" --menu %*
if not errorlevel 1 exit /b 0

:failed
pause
exit /b 1
