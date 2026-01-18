#!/bin/bash

echo ""
echo "========================================"
echo "  AI智能客服系统 - 一键安装脚本"
echo "========================================"
echo ""

# 检查Python
if ! command -v python3 &> /dev/null; then
    echo "❌ 未检测到Python，请先安装Python 3.9+"
    echo "Ubuntu/Debian: sudo apt install python3 python3-pip"
    echo "macOS: brew install python3"
    exit 1
fi

# 检查Node.js
if ! command -v node &> /dev/null; then
    echo "❌ 未检测到Node.js，请先安装Node.js 16+"
    echo "Ubuntu/Debian: curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash - && sudo apt install -y nodejs"
    echo "macOS: brew install node"
    exit 1
fi

echo "✅ 环境检查通过"
echo ""

# 创建必要目录
echo "📁 创建项目目录..."
mkdir -p data
mkdir -p database
mkdir -p backend/uploads
mkdir -p backend/logs

# 创建环境配置文件
if [ ! -f .env ]; then
    echo "📝 创建环境配置文件..."
    cp env.example .env
    echo "✅ 已创建 .env 文件"
fi

# 配置pip镜像源
echo ""
echo "📦 配置Python镜像源（使用清华源加速）..."
pip3 config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple

# 安装后端依赖
echo ""
echo "📦 安装后端Python依赖..."
echo "提示：使用清华镜像源，安装速度更快"
echo ""
cd backend
pip3 install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if [ $? -ne 0 ]; then
    echo "⚠️  清华源安装失败，尝试使用阿里源..."
    pip3 install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
    if [ $? -ne 0 ]; then
        echo "❌ 后端依赖安装失败"
        exit 1
    fi
fi
cd ..
echo "✅ 后端依赖安装完成"

# 初始化数据库
echo ""
echo "📊 初始化SQLite数据库..."
python3 backend/init_db.py
if [ $? -ne 0 ]; then
    echo "❌ 数据库初始化失败"
    exit 1
fi

# 配置npm镜像源
echo ""
echo "📦 配置npm镜像源（使用淘宝源加速）..."
npm config set registry https://registry.npmmirror.com

# 安装前端依赖
echo ""
echo "📦 安装前端Node.js依赖..."
echo "提示：使用淘宝镜像源，安装速度更快"
echo ""`
cd frontend
npm install
if [ $? -ne 0 ]; then
    echo "❌ 前端依赖安装失败"
    exit 1
fi
cd ..
echo "✅ 前端依赖安装完成"

# 设置启动脚本权限
chmod +x start_dev.sh

echo ""
echo "========================================"
echo "  🎉 安装完成！"
echo "========================================"
echo ""
echo "📝 后续步骤："
echo ""
echo "1. 编辑 .env 文件配置模型（可选）"
echo "   默认使用ChatGLM3-6B模型"
echo ""
echo "2. 运行 ./start_dev.sh 启动服务"
echo ""
echo "3. 访问 http://localhost:3000"
echo ""
echo "💡 提示："
echo "   - 首次启动会自动下载AI模型（约13GB）"
echo "   - 下载速度取决于网络状况"
echo "   - 使用SQLite数据库，无需额外配置"
echo "   - 默认账户: admin / admin123"
echo ""
