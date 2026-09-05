@echo off
chcp 65001 >nul
title GreenGrid 环境安装
cd /d "%~dp0"

echo ========================================
echo   GreenGrid 环境安装脚本
echo   （仅在内置环境无法使用时运行）
echo ========================================
echo.

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到Python！请先安装Python 3.11+：https://www.python.org/downloads/
    echo 安装时请勾选 "Add Python to PATH"
    pause
    exit /b 1
)

echo [1/3] 创建虚拟环境...
cd backend
python -m venv .venv
if %errorlevel% neq 0 (
    echo [错误] 创建虚拟环境失败
    pause
    exit /b 1
)

echo [2/3] 安装依赖（需要联网，约2-3分钟）...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -e ".[dev]" 2>nul
if %errorlevel% neq 0 (
    echo 尝试安装核心依赖...
    .venv\Scripts\python.exe -m pip install fastapi uvicorn sqlalchemy aiosqlite pydantic pydantic-settings cryptography httpx
)

echo [3/3] 验证安装...
.venv\Scripts\python.exe -c "from greenflex.api import app; print('OK')"
if %errorlevel% neq 0 (
    echo [警告] 部分依赖可能缺失，请查看上方错误信息
) else (
    echo.
    echo ========================================
    echo   安装完成！请运行 启动.bat
    echo ========================================
)
cd ..
pause
