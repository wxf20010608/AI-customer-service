#!/bin/bash

echo ""
echo "========================================"
echo "  AI智能客服系统 - 开发环境启动"
echo "========================================"
echo ""

# 检查Python
if ! command -v python3 &> /dev/null; then
    echo "❌ 未检测到Python，请先安装Python 3.9+"
    exit 1
fi

# 检查Node.js
if ! command -v node &> /dev/null; then
    echo "❌ 未检测到Node.js，请先安装Node.js 16+"
    exit 1
fi

# 检查并创建环境文件
if [ ! -f .env ]; then
    echo "📝 创建环境配置文件..."
    cp env.example .env
    echo "✅ 已创建 .env 文件"
    echo ""
fi

# 创建数据目录
mkdir -p data
mkdir -p backend/uploads
mkdir -p backend/logs

# 设置HuggingFace镜像（加速模型下载）
echo "🌐 配置HuggingFace镜像加速..."
export HF_ENDPOINT=https://hf-mirror.com

# 初始化SQLite数据库
if [ ! -f data/ai_customer.db ]; then
    echo "📊 初始化SQLite数据库..."
    sqlite3 data/ai_customer.db < database/init_sqlite.sql
    echo "✅ 数据库初始化完成"
    echo ""
fi

echo "🚀 启动后端服务..."
echo ""
cd backend && python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!
cd ..

sleep 3

echo "🎨 启动前端服务..."
echo ""
cd frontend && npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "========================================"
echo "  ✅ 启动完成！"
echo "========================================"
echo ""
echo "📱 访问地址："
echo "   前端: http://localhost:3000"
echo "   后端: http://localhost:8000"
echo "   API文档: http://localhost:8000/docs"
echo ""
echo "💡 提示："
echo "   - 使用SQLite数据库（无需配置）"
echo "   - 使用开源模型（无需API密钥）"
echo "   - 首次启动会自动下载模型（需要时间）"
echo ""
echo "🛑 停止服务：按 Ctrl+C"
echo ""

# 等待中断信号
trap "echo ''; echo '正在停止服务...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM

# 保持脚本运行
wait
