@echo off
setlocal
cd /d "%~dp0"

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\Attack-Console.ps1" %*
set "ATTACK_EXIT_CODE=%ERRORLEVEL%"

if not "%ATTACK_EXIT_CODE%"=="0" (
    echo.
    echo Attack console exited with an error. Review the message above.
    if /I not "%~1"=="-DryRun" pause
)

endlocal & exit /b %ATTACK_EXIT_CODE%
