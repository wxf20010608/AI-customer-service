@echo off
chcp 65001 >nul
echo.
echo 🚀 启动AI多模态客服系统...
echo.

REM 检查Docker是否安装
docker --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Docker未安装，请先安装Docker Desktop
    pause
    exit /b 1
)

docker-compose --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Docker Compose未安装，请先安装Docker Compose
    pause
    exit /b 1
)

REM 检查环境变量文件
if not exist .env (
    echo 📝 创建环境变量文件...
    copy env.example .env >nul
    echo ⚠️  请编辑 .env 文件，配置必要的环境变量（如API密钥等）
    echo    重要配置项：
    echo    - OPENAI_API_KEY: OpenAI API密钥
    echo    - DASHSCOPE_API_KEY: 通义千问API密钥
    echo    - SECRET_KEY: 应用密钥
    echo.
    pause
)

REM 创建必要的目录
echo 📁 创建必要的目录...
if not exist "backend\uploads\images" mkdir "backend\uploads\images"
if not exist "backend\uploads\audio" mkdir "backend\uploads\audio"
if not exist "backend\uploads\files" mkdir "backend\uploads\files"
if not exist "backend\logs" mkdir "backend\logs"
if not exist "mysql\data" mkdir "mysql\data"
if not exist "redis\data" mkdir "redis\data"

REM 构建并启动服务
echo 🔨 构建Docker镜像...
docker-compose build

echo 🚀 启动服务...
docker-compose up -d

REM 等待服务启动
echo ⏳ 等待服务启动...
timeout /t 30 /nobreak >nul

REM 检查服务状态
echo 🔍 检查服务状态...
docker-compose ps

REM 检查后端健康状态
echo 🏥 检查后端健康状态...
curl -f http://localhost:8000/health >nul 2>&1
if errorlevel 1 (
    echo ❌ 后端服务异常，请检查日志
    docker-compose logs backend
) else (
    echo ✅ 后端服务正常
)

REM 检查前端服务
echo 🌐 检查前端服务...
curl -f http://localhost:3000 >nul 2>&1
if errorlevel 1 (
    echo ❌ 前端服务异常，请检查日志
    docker-compose logs frontend
) else (
    echo ✅ 前端服务正常
)

echo.
echo 🎉 AI多模态客服系统启动完成！
echo.
echo 📱 访问地址：
echo    前端应用: http://localhost
echo    API文档:  http://localhost/docs
echo    管理后台: http://localhost/admin
echo.
echo 🔧 管理命令：
echo    查看日志: docker-compose logs -f [服务名]
echo    停止服务: docker-compose down
echo    重启服务: docker-compose restart [服务名]
echo.
echo 📊 默认账户：
echo    管理员: admin / admin123
echo    客服:   agent / agent123
echo.
echo ⚠️  首次使用请先配置API密钥，否则AI功能无法正常工作
echo.
pause
