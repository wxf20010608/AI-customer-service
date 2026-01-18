@echo off
chcp 65001 >nul
cd /d "%~dp0backend"

REM 使用正确的Python环境
if exist "D:\envs\AI_env\python.exe" (
    echo 使用Python环境: D:\envs\AI_env\python.exe
    D:\envs\AI_env\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
) else (
    echo ⚠️ 未找到 D:\envs\AI_env\python.exe，使用系统Python
    python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
)

