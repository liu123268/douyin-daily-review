@echo off
chcp 65001 >nul
setlocal
set HERE=%~dp0
rem HERE 形如 D:\DailyReview\，去掉末尾反斜杠当作项目根
set PROJECT_ROOT=%HERE:~0,-1%
set VENV_PY=%PROJECT_ROOT%\.douyin-venv\Scripts\python.exe
set CFG=%PROJECT_ROOT%\_抖音监控工作区\tools\downloader_config.yml
echo [用途] 一键启动.bat 反复报"反爬限制/403"时，先跑本脚本刷新抖音登录 Cookie
echo [步骤] 稍后会弹出浏览器，请在里面登录抖音；登录成功后回到本窗口等待写入完成
cd /d "%PROJECT_ROOT%\douyin-downloader"
"%VENV_PY%" -m tools.cookie_fetcher --config "%CFG%"
set RC=%ERRORLEVEL%
cd /d "%PROJECT_ROOT%"
if not "%RC%"=="0" (
    echo [FAIL] Cookie 刷新失败，错误码 %RC%
    pause
    exit /b %RC%
)
echo [DONE] Cookie 已刷新，现在可以重新双击 一键启动.bat
pause
endlocal
