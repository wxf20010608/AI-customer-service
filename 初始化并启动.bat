@echo off
chcp 65001 >nul
echo ========================================
echo   AI客服系统 - 初始化并启动
echo ========================================
echo.

REM 切换到项目根目录
cd /d "%~dp0"

REM 激活虚拟环境
if exist "D:\envs\AI_env\Scripts\activate.bat" (
    echo [1/5] 激活虚拟环境...
    call D:\envs\AI_env\Scripts\activate.bat
    echo ✅ 虚拟环境已激活
) else (
    echo ⚠️ 虚拟环境未找到，使用系统Python
)
echo.

REM 初始化数据库
if not exist "data\ai_customer.db" (
    echo [2/5] 初始化数据库...
    python backend\init_db.py
    if errorlevel 1 (
        echo ❌ 数据库初始化失败！
        pause
        exit /b 1
    )
) else (
    echo [2/5] ✅ 数据库已存在
)
echo.

REM 检查npm
echo [3/5] 检查Node.js环境...
where node >nul 2>&1
if errorlevel 1 (
    echo ❌ Node.js未安装！请先安装Node.js
    echo 下载地址: https://nodejs.org/
    pause
    exit /b 1
)
node --version
npm --version
echo ✅ Node.js环境正常
echo.

REM 安装前端依赖
echo [4/5] 检查前端依赖...
cd frontend
if not exist "node_modules" (
    echo 正在安装前端依赖...
    call npm config set registry https://registry.npmmirror.com
    call npm install
    if errorlevel 1 (
        echo ❌ 前端依赖安装失败！
        pause
        exit /b 1
    )
    echo ✅ 前端依赖安装完成
) else (
    echo ✅ 前端依赖已存在
)
cd ..
echo.

REM 启动服务
echo [5/5] 启动服务...
echo.

echo 正在启动后端（端口8000）...
start "AI客服-后端" cmd /k "cd /d %~dp0backend && D:\envs\AI_env\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"

timeout /t 5 /nobreak >nul

echo 正在启动前端（端口5173）...
start "AI客服-前端" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo ========================================
echo ✅ 服务启动完成！
echo ========================================
echo.
echo 🌐 访问地址：
echo   前端: http://localhost:5173
echo   后端: http://localhost:8000
echo   API文档: http://localhost:8000/docs
echo.
echo 📝 默认账户：
echo   管理员: admin / admin123
echo   客服: agent / agent123
echo.
echo 💡 提示：
echo   - 两个新窗口已打开（前端和后端）
echo   - 要停止服务，请关闭对应窗口
echo   - 前端需要等待10-30秒编译完成
echo ========================================
echo.

pause

