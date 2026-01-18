@echo off
chcp 65001 > nul
title AI客服系统 - 完整启动
cls

echo ╔════════════════════════════════════════════╗
echo ║     AI智能客服系统 - 完整启动脚本          ║
echo ╚════════════════════════════════════════════╝
echo.

REM 步骤1: 激活环境
echo [步骤 1/5] 激活conda环境...
call conda activate ai_customer_service
if %errorlevel% neq 0 (
    echo ❌ 环境不存在，正在创建...
    conda create -n ai_customer_service python=3.10 -y
    call conda activate ai_customer_service
)
echo ✓ 环境已激活
echo.

REM 步骤2: 更新依赖
echo [步骤 2/5] 更新Python依赖...
echo 这可能需要几分钟，请耐心等待...
cd backend
pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install -r requirements.txt --upgrade -i https://pypi.tuna.tsinghua.edu.cn/simple
if %errorlevel% neq 0 (
    echo ❌ 依赖安装失败
    pause
    exit /b 1
)
cd ..
echo ✓ 依赖更新完成
echo.

REM 步骤3: 初始化数据库
echo [步骤 3/5] 初始化数据库...
if not exist "data" mkdir data
if not exist "data\ai_customer.db" (
    echo 正在创建数据库...
    python backend/init_db.py
    echo ✓ 数据库创建完成
) else (
    echo ✓ 数据库已存在
)
echo.

REM 步骤4: 检查前端依赖
echo [步骤 4/5] 检查前端依赖...
cd frontend
if not exist "node_modules" (
    echo 正在安装前端依赖...
    call npm config set registry https://registry.npmmirror.com
    call npm install
    if %errorlevel% neq 0 (
        echo ⚠ 前端依赖安装失败，跳过前端启动
        cd ..
        goto BACKEND_ONLY
    )
    echo ✓ 前端依赖安装完成
) else (
    echo ✓ 前端依赖已存在
)
cd ..
echo.

REM 步骤5: 启动服务
echo [步骤 5/5] 启动服务...
echo.
echo ════════════════════════════════════════════
echo   后端地址: http://localhost:8000
echo   API文档: http://localhost:8000/docs
echo   前端地址: http://localhost:5173
echo ════════════════════════════════════════════
echo.
echo 正在启动后端和前端...
echo 按 Ctrl+C 停止所有服务
echo.

REM 启动后端（后台）
start "AI客服-后端" cmd /k "cd /d %CD%\backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

REM 等待2秒让后端先启动
timeout /t 2 /nobreak >nul

REM 启动前端
start "AI客服-前端" cmd /k "cd /d %CD%\frontend && npm run dev"

echo.
echo ✓ 服务启动完成！
echo.
echo 提示：
echo  - 两个新窗口已打开（后端和前端）
echo  - 在各自窗口中按 Ctrl+C 可停止对应服务
echo  - 关闭本窗口不会停止服务
echo.
pause
exit

:BACKEND_ONLY
echo.
echo ════════════════════════════════════════════
echo   仅启动后端服务
echo   后端地址: http://localhost:8000
echo   API文档: http://localhost:8000/docs
echo ════════════════════════════════════════════
echo.
cd backend
set PYTHONPATH=%CD%
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
pause

