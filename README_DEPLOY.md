# Docker部署快速指南

## 🚀 快速部署步骤

### 1. 在服务器上准备环境

```bash
# 使用XShell连接到服务器后执行

# 克隆或上传项目
cd /opt
git clone <your-repo-url> ai-customer-service
cd ai-customer-service

# 配置环境变量
cp .env.example .env
vi .env  # 编辑并配置MODEL_API_KEY等必要信息
```

### 2. 一键部署

```bash
# 给脚本执行权限
chmod +x deploy.sh

# 基础部署（后端+前端）
./deploy.sh basic

# 或完整部署（包含Redis和Nginx）
./deploy.sh full
```

### 3. 验证部署

```bash
# 查看服务状态
docker-compose ps

# 测试后端健康检查
curl http://localhost:8000/health

# 访问前端
# 浏览器打开: http://your-server-ip:3000
```

## 📝 常用命令

```bash
# 查看日志
docker-compose logs -f backend

# 重启服务
docker-compose restart

# 停止服务
docker-compose stop

# 更新服务（重新构建）
docker-compose build --no-cache
docker-compose up -d
```

## ⚙️ 配置说明

**必须配置的环境变量（.env文件）：**

- `MODEL_API_KEY`: AI模型API密钥（必须）
- `SECRET_KEY`: 应用密钥（生产环境必须修改）
- `JWT_SECRET_KEY`: JWT密钥（生产环境必须修改）

详细配置说明请查看 [DEPLOY.md](./DEPLOY.md)

