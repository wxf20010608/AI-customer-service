# AI智能客服系统 - Docker部署指南

本文档说明如何在Docker和XShell服务器环境中部署AI智能客服系统。

## 📋 前置要求

- Docker Engine 20.10+ 和 Docker Compose 2.0+
- 服务器至少 4GB RAM（推荐 8GB+）
- 磁盘空间至少 10GB
- 已安装 XShell 或类似SSH客户端

## 🚀 快速开始

### 1. 准备工作

#### 1.1 上传项目到服务器

使用XShell连接到服务器后，上传项目文件：

```bash
# 方式1：使用git克隆（推荐）
git clone <your-repo-url> ai-customer-service
cd ai-customer-service

# 方式2：使用scp上传
# 在本地执行：
# scp -r /path/to/project root@your-server-ip:/opt/ai-customer-service
```

#### 1.2 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑环境变量（必须配置API密钥）
vi .env
```

**重要配置项：**

```env
# 必须配置AI模型API密钥
MODEL_API_KEY=sk-your-api-key-here

# 生产环境必须修改密钥
SECRET_KEY=your-strong-random-secret-key
JWT_SECRET_KEY=your-jwt-secret-key

# 配置允许的前端域名
CORS_ORIGINS=http://your-domain.com,https://your-domain.com
```

### 2. Docker部署

#### 2.1 仅部署基础服务（后端+前端）

```bash
# 构建并启动服务
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f
```

#### 2.2 部署完整服务（包含Redis和Nginx）

```bash
# 启动所有服务包括Redis和Nginx
docker-compose --profile with-redis --profile with-nginx up -d

# 如果只需要Redis
docker-compose --profile with-redis up -d
```

### 3. 初始化数据库

```bash
# 进入后端容器
docker-compose exec backend bash

# 初始化数据库
python scripts/init_db_simple.py

# 如果需要导入知识库
python scripts/init_knowledge_base.py

# 退出容器
exit
```

或者从主机执行：

```bash
docker-compose exec backend python scripts/init_db_simple.py
```

### 4. 验证部署

```bash
# 检查后端健康状态
curl http://localhost:8000/health

# 检查前端
curl http://localhost:3000

# 查看所有容器状态
docker-compose ps
```

## 📝 常用操作

### 查看日志

```bash
# 查看所有服务日志
docker-compose logs -f

# 查看特定服务日志
docker-compose logs -f backend
docker-compose logs -f frontend

# 查看最近100行日志
docker-compose logs --tail=100 backend
```

### 重启服务

```bash
# 重启所有服务
docker-compose restart

# 重启特定服务
docker-compose restart backend

# 停止服务
docker-compose stop

# 启动服务
docker-compose start
```

### 更新服务

```bash
# 停止服务
docker-compose down

# 重新构建镜像
docker-compose build --no-cache

# 启动服务
docker-compose up -d
```

### 清理数据

```bash
# 停止并删除容器（保留数据卷）
docker-compose down

# 停止并删除容器和数据卷（危险：会删除所有数据）
docker-compose down -v
```

## 🔧 配置说明

### 端口配置

默认端口映射：
- 后端API: `8000`
- 前端: `3000`
- Redis: `6379`
- Nginx: `80` (HTTP), `443` (HTTPS)

修改端口在 `docker-compose.yml` 中：

```yaml
ports:
  - "9000:8000"  # 主机端口:容器端口
```

### 数据持久化

数据通过volume挂载到主机：
- 数据库: `./backend/data`
- 上传文件: `./backend/uploads`
- 日志: `./backend/logs`

**重要：** 定期备份 `./backend/data` 目录！

### 环境变量

主要环境变量（在 `.env` 文件中配置）：

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `MODEL_API_KEY` | AI模型API密钥 | 必须配置 |
| `MODEL_API_TYPE` | 模型类型 | `dashscope` |
| `MODEL_NAME` | 文本模型名称 | `qwen-turbo` |
| `SECRET_KEY` | 应用密钥 | 必须修改 |
| `DEBUG` | 调试模式 | `False` |
| `REDIS_ENABLED` | 启用Redis | `False` |
| `CORS_ORIGINS` | 允许的域名 | `http://localhost:3000` |

## 🔒 安全建议

1. **生产环境必须修改的配置：**
   - `SECRET_KEY`: 使用强随机密钥
   - `JWT_SECRET_KEY`: 使用强随机密钥
   - `MODEL_API_KEY`: 保护API密钥，不要泄露

2. **防火墙配置：**
   ```bash
   # 只开放必要端口
   # 前端：80/443
   # 后端：8000（建议不对外开放，通过Nginx代理）
   ```

3. **使用HTTPS：**
   - 配置Nginx SSL证书
   - 修改 `nginx/nginx.conf` 配置HTTPS

4. **定期备份：**
   ```bash
   # 备份数据库
   docker-compose exec backend cp /app/data/ai_customer.db /app/data/backup_$(date +%Y%m%d).db
   ```

## 🐛 故障排查

### 后端无法启动

```bash
# 查看详细错误日志
docker-compose logs backend

# 检查环境变量
docker-compose exec backend env | grep MODEL

# 检查端口占用
netstat -tuln | grep 8000
```

### 前端无法访问后端

1. 检查后端健康状态：`curl http://localhost:8000/health`
2. 检查CORS配置：确保前端域名在 `CORS_ORIGINS` 中
3. 检查网络连接：`docker-compose exec frontend ping backend`

### 模型API调用失败

1. 检查API密钥：`docker-compose exec backend env | grep MODEL_API_KEY`
2. 检查网络连接（是否能访问API服务）
3. 查看模型服务日志

### 数据库问题

```bash
# 重新初始化数据库
docker-compose exec backend python scripts/init_db_simple.py

# 检查数据库文件
docker-compose exec backend ls -lh /app/data/
```

## 📊 监控和维护

### 查看资源使用

```bash
# 查看容器资源使用
docker stats

# 查看磁盘使用
docker system df
```

### 日志管理

```bash
# 配置日志轮转（在docker-compose.yml中添加）
logging:
  driver: "json-file"
  options:
    max-size: "10m"
    max-file: "3"
```

### 性能优化

1. **启用Redis缓存：**
   ```bash
   docker-compose --profile with-redis up -d
   ```
   并在 `.env` 中设置 `REDIS_ENABLED=True`

2. **调整worker数量：**
   修改 `docker-compose.yml` 中的启动命令：
   ```yaml
   command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
   ```

## 📞 技术支持

如遇到问题，请提供以下信息：
- Docker版本：`docker --version`
- Docker Compose版本：`docker-compose --version`
- 错误日志：`docker-compose logs > logs.txt`
- 系统信息：`uname -a`

## 📚 相关文档

- [Docker官方文档](https://docs.docker.com/)
- [Docker Compose文档](https://docs.docker.com/compose/)
- [项目README](./README.md)

