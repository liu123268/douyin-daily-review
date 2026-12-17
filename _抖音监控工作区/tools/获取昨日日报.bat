@echo off
chcp 65001 >nul
setlocal
set HERE=%~dp0
for %%I in ("%HERE%..\..") do set PROJECT_ROOT=%%~fI
set VENV_PY=%PROJECT_ROOT%\.douyin-venv\Scripts\python.exe
set RUN_DAILY=%HERE%run_daily.py
"%VENV_PY%" "%RUN_DAILY%" --yesterday
set RC=%ERRORLEVEL%
if not "%RC%"=="0" (
    echo [FAIL] Error code %RC%
    pause
    exit /b %RC%
)
echo [DONE]
pause
endlocal
