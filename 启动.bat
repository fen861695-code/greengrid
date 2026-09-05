@echo off
chcp 65001 >nul
title GreenGrid 算电协同智能交易平台
cd /d "%~dp0"

echo ========================================
echo   GreenGrid 算电协同智能交易平台
echo   一键启动（离线模式，无需GPU和API Key）
echo ========================================
echo.

set PORT=8000

REM === 检查端口占用 ===
netstat -aon | findstr ":%PORT% " | findstr LISTENING >nul 2>&1
if %errorlevel%==0 (
    echo [提示] 端口 %PORT% 已被占用，可能平台已经在运行中。
    echo 正在打开浏览器...
    start http://127.0.0.1:%PORT%
    pause
    exit /b 0
)

REM === 选择Python ===
set PYTHON=
if exist "backend\.venv\Scripts\python.exe" (
    set "PYTHON=backend\.venv\Scripts\python.exe"
    echo [1/3] 使用内置Python环境...
) else (
    where python >nul 2>&1
    if %errorlevel%==0 (
        set "PYTHON=python"
        echo [1/3] 使用系统Python...
    ) else (
        echo [错误] 未找到Python！请安装Python 3.11+ 或运行 安装依赖.bat
        pause
        exit /b 1
    )
)

echo [2/3] 启动后端服务（含前端页面，单端口）...
echo.
echo   访问地址: http://127.0.0.1:%PORT%
echo   API文档:  http://127.0.0.1:%PORT%/docs
echo.
echo   关闭此窗口即可停止服务
echo ========================================
echo.

REM 3秒后打开浏览器
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:%PORT%"

REM 启动服务
cd backend
"%PYTHON%" -m uvicorn greenflex.api:app --host 127.0.0.1 --port %PORT%
cd ..
pause
