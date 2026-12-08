@echo off
setlocal
cd /d "%~dp0"

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\Stop-ReactorDemo.ps1" %*
set "DEMO_EXIT_CODE=%ERRORLEVEL%"

if not "%DEMO_EXIT_CODE%"=="0" (
    echo.
    echo Reactor demo shutdown failed. Review the message above.
    if /I not "%~1"=="-DryRun" pause
)

endlocal & exit /b %DEMO_EXIT_CODE%
