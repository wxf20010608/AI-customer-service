@echo off
chcp 65001 > nul
echo ========================================
echo 重启前端服务
echo ========================================
echo.

cd /d "%~dp0frontend"

echo [1/2] 停止可能存在的进程...
taskkill /F /IM node.exe /T 2>nul
timeout /t 2 /nobreak > nul

echo.
echo [2/2] 启动前端开发服务器...
echo.
echo 前端将运行在: http://localhost:3000
echo.
echo ----------------------------------------
echo 如需停止服务，请按 Ctrl+C
echo ----------------------------------------
echo.

npm run dev

pause

