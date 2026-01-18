@echo off
chcp 65001 > nul
echo ========================================
echo AI客服系统 - 前端启动脚本
echo ========================================
echo.

cd frontend

echo [1/2] 检查依赖...
if not exist "node_modules\" (
    echo 依赖未安装，正在安装...
    echo 使用淘宝镜像加速下载...
    call npm install --registry=https://registry.npmmirror.com
    if %errorlevel% neq 0 (
        echo.
        echo ❌ 依赖安装失败！
        echo.
        echo 可能的原因：
        echo 1. Node.js未安装或版本过低
        echo 2. 网络连接问题
        echo.
        echo 解决方案：
        echo 1. 安装Node.js 16+: https://nodejs.org/
        echo 2. 重启终端后再试
        echo.
        pause
        exit /b 1
    )
    echo ✓ 依赖安装完成
) else (
    echo ✓ 依赖已安装
)
echo.

echo [2/2] 启动前端开发服务器...
echo ========================================
echo 前端地址: http://localhost:5173
echo 后端API: http://localhost:8000
echo.
echo 按 Ctrl+C 停止服务器
echo ========================================
echo.

call npm run dev

pause

