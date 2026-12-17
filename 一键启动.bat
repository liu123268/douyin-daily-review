@echo off
chcp 65001 >nul
setlocal
set HERE=%~dp0
rem HERE 形如 D:\DailyReview\，去掉末尾反斜杠当作项目根
set PROJECT_ROOT=%HERE:~0,-1%
set VENV_PY=%PROJECT_ROOT%\.douyin-venv\Scripts\python.exe
set RUN_DAILY=%PROJECT_ROOT%\_抖音监控工作区\tools\run_daily.py
echo [项目根] %PROJECT_ROOT%
"%VENV_PY%" "%RUN_DAILY%" --open-summary
set RC=%ERRORLEVEL%
rem 跑完后把 cmd 窗口工作目录切回 D:\DailyReview，方便用户继续操作
cd /d "%PROJECT_ROOT%"
if not "%RC%"=="0" (
    echo [FAIL] Error code %RC%
    pause
    exit /b %RC%
)
echo [DONE] 汇总日报已生成在 %PROJECT_ROOT%\汇总\
pause
endlocal
