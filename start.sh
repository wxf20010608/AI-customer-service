#!/bin/bash

# AI多模态客服系统启动脚本

echo "🚀 启动AI多模态客服系统..."

# 检查Docker是否安装
if ! command -v docker &> /dev/null; then
    echo "❌ Docker未安装，请先安装Docker"
    exit 1
fi

if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose未安装，请先安装Docker Compose"
    exit 1
fi

# 检查环境变量文件
if [ ! -f .env ]; then
    echo "📝 创建环境变量文件..."
    cp env.example .env
    echo "⚠️  请编辑 .env 文件，配置必要的环境变量（如API密钥等）"
    echo "   重要配置项："
    echo "   - OPENAI_API_KEY: OpenAI API密钥"
    echo "   - DASHSCOPE_API_KEY: 通义千问API密钥"
    echo "   - SECRET_KEY: 应用密钥"
    echo ""
    read -p "配置完成后按回车继续..."
fi

# 创建必要的目录
echo "📁 创建必要的目录..."
mkdir -p backend/uploads/{images,audio,files}
mkdir -p backend/logs
mkdir -p mysql/data
mkdir -p redis/data

# 设置权限
chmod -R 755 backend/uploads
chmod -R 755 backend/logs

# 构建并启动服务
echo "🔨 构建Docker镜像..."
docker-compose build

echo "🚀 启动服务..."
docker-compose up -d

# 等待服务启动
echo "⏳ 等待服务启动..."
sleep 30

# 检查服务状态
echo "🔍 检查服务状态..."
docker-compose ps

# 检查后端健康状态
echo "🏥 检查后端健康状态..."
if curl -f http://localhost:8000/health > /dev/null 2>&1; then
    echo "✅ 后端服务正常"
else
    echo "❌ 后端服务异常，请检查日志"
    docker-compose logs backend
fi

# 检查前端服务
echo "🌐 检查前端服务..."
if curl -f http://localhost:3000 > /dev/null 2>&1; then
    echo "✅ 前端服务正常"
else
    echo "❌ 前端服务异常，请检查日志"
    docker-compose logs frontend
fi

echo ""
echo "🎉 AI多模态客服系统启动完成！"
echo ""
echo "📱 访问地址："
echo "   前端应用: http://localhost"
echo "   API文档:  http://localhost/docs"
echo "   管理后台: http://localhost/admin"
echo ""
echo "🔧 管理命令："
echo "   查看日志: docker-compose logs -f [服务名]"
echo "   停止服务: docker-compose down"
echo "   重启服务: docker-compose restart [服务名]"
echo ""
echo "📊 默认账户："
echo "   管理员: admin / admin123"
echo "   客服:   agent / agent123"
echo ""
echo "⚠️  首次使用请先配置API密钥，否则AI功能无法正常工作"
