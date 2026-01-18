@echo off
chcp 65001 >nul
echo.
echo ========================================
echo   AI智能客服系统 - 一键安装脚本
echo ========================================
echo.

REM 检查Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ 未检测到Python，请先安装Python 3.9+
    echo 下载地址: https://www.python.org/downloads/
    pause
    exit /b 1
)

REM 检查Node.js
node --version >nul 2>&1
if errorlevel 1 (
    echo ❌ 未检测到Node.js，请先安装Node.js 16+
    echo 下载地址: https://nodejs.org/
    pause
    exit /b 1
)

echo ✅ 环境检查通过
echo.

REM 创建必要目录
echo 📁 创建项目目录...
if not exist data mkdir data
if not exist database mkdir database
if not exist backend\uploads mkdir backend\uploads
if not exist backend\logs mkdir backend\logs

REM 创建环境配置文件
if not exist .env (
    echo 📝 创建环境配置文件...
    copy env.example .env >nul
    echo ✅ 已创建 .env 文件
)

REM 配置pip镜像源
echo.
echo 📦 配置Python镜像源（使用清华源加速）...
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple

REM 安装后端依赖
echo.
echo 📦 安装后端Python依赖...
echo 提示：使用清华镜像源，安装速度更快
echo.
cd backend
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if errorlevel 1 (
    echo ⚠️  清华源安装失败，尝试使用阿里源...
    pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
    if errorlevel 1 (
        echo ❌ 后端依赖安装失败
        cd ..
        pause
        exit /b 1
    )
)
cd ..
echo ✅ 后端依赖安装完成

REM 初始化数据库
echo.
echo 📊 初始化SQLite数据库...
python backend\init_db.py
if errorlevel 1 (
    echo ❌ 数据库初始化失败
    pause
    exit /b 1
)

REM 配置npm镜像源
echo.
echo 📦 配置npm镜像源（使用淘宝源加速）...
call npm config set registry https://registry.npmmirror.com

REM 安装前端依赖
echo.
echo 📦 安装前端Node.js依赖...
echo 提示：使用淘宝镜像源，安装速度更快
echo.
cd frontend
call npm install
if errorlevel 1 (
    echo ❌ 前端依赖安装失败
    cd ..
    pause
    exit /b 1
)
cd ..
echo ✅ 前端依赖安装完成

echo.
echo ========================================
echo   🎉 安装完成！
echo ========================================
echo.
echo 📝 后续步骤：
echo.
echo 1. 编辑 .env 文件配置模型（可选）
echo    默认使用ChatGLM3-6B模型
echo.
echo 2. 运行 start_dev.bat 启动服务
echo.
echo 3. 访问 http://localhost:3000
echo.
echo 💡 提示：
echo    - 首次启动会自动下载AI模型（约13GB）
echo    - 下载速度取决于网络状况
echo    - 使用SQLite数据库，无需额外配置
echo    - 默认账户: admin / admin123
echo.
pause
