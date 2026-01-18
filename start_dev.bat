@echo off
chcp 65001 >nul
echo.
echo ========================================
echo   AI智能客服系统 - 开发环境启动
echo ========================================
echo.

REM 检查Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ 未检测到Python，请先安装Python 3.9+
    pause
    exit /b 1
)

REM 检查Node.js
node --version >nul 2>&1
if errorlevel 1 (
    echo ❌ 未检测到Node.js，请先安装Node.js 16+
    pause
    exit /b 1
)

REM 检查并创建环境文件
if not exist .env (
    echo 📝 创建环境配置文件...
    copy env.example .env >nul
    echo ✅ 已创建 .env 文件
    echo.
)

REM 创建数据目录
if not exist data mkdir data
if not exist backend\uploads mkdir backend\uploads
if not exist backend\logs mkdir backend\logs

REM 设置HuggingFace镜像（加速模型下载）
echo 🌐 配置HuggingFace镜像加速...
set HF_ENDPOINT=https://hf-mirror.com

echo 🚀 启动后端服务...
echo.
start "AI客服-后端" cmd /k "cd backend && python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000"

timeout /t 3 /nobreak >nul

echo 🎨 启动前端服务...
echo.
start "AI客服-前端" cmd /k "cd frontend && npm run dev"

echo.
echo ========================================
echo   ✅ 启动完成！
echo ========================================
echo.
echo 📱 访问地址：
echo    前端: http://localhost:3000
echo    后端: http://localhost:8000
echo    API文档: http://localhost:8000/docs
echo.
echo 💡 提示：
echo    - 使用SQLite数据库（无需配置）
echo    - 使用开源模型（无需API密钥）
echo    - 首次启动会自动下载模型（需要时间）
echo.
echo 🛑 停止服务：关闭相应的命令窗口即可
echo.
pause
