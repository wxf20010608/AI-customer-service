#!/bin/bash

# ============================================
# AI智能客服系统 - Docker部署脚本
# ============================================

set -e  # 遇到错误立即退出

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 打印信息
info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 检查Docker是否安装
check_docker() {
    if ! command -v docker &> /dev/null; then
        error "Docker未安装，请先安装Docker"
        exit 1
    fi
    
    if ! command -v docker-compose &> /dev/null; then
        error "Docker Compose未安装，请先安装Docker Compose"
        exit 1
    fi
    
    info "Docker检查通过"
}

# 检查环境变量文件
check_env() {
    if [ ! -f .env ]; then
        warn ".env文件不存在，从模板创建..."
        if [ -f .env.example ]; then
            cp .env.example .env
            warn "请编辑 .env 文件，配置必要的环境变量（特别是MODEL_API_KEY）"
            read -p "按Enter继续，或Ctrl+C退出编辑 .env 文件..."
        else
            error ".env.example文件不存在，无法创建.env文件"
            exit 1
        fi
    fi
    
    # 检查关键配置
    if ! grep -q "MODEL_API_KEY=sk-" .env 2>/dev/null; then
        if ! grep -q "MODEL_API_KEY=sk-your-api-key-here" .env 2>/dev/null; then
            warn "MODEL_API_KEY可能未正确配置，请检查.env文件"
        fi
    fi
}

# 创建必要的目录
create_dirs() {
    info "创建必要的目录..."
    mkdir -p backend/data
    mkdir -p backend/uploads/{images,audio,documents}
    mkdir -p backend/logs
    mkdir -p nginx/conf.d
    mkdir -p nginx/ssl
}

# 初始化数据库
init_database() {
    info "检查数据库..."
    if [ ! -f backend/data/ai_customer.db ]; then
        info "数据库不存在，初始化数据库..."
        docker-compose run --rm backend python scripts/init_db_simple.py || {
            error "数据库初始化失败"
            exit 1
        }
        
        # 询问是否导入知识库
        read -p "是否导入初始知识库？(y/n) " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            info "导入知识库..."
            docker-compose run --rm backend python scripts/init_knowledge_base.py || {
                warn "知识库导入失败，可以稍后手动导入"
            }
        fi
    else
        info "数据库已存在，跳过初始化"
    fi
}

# 构建镜像
build_images() {
    info "构建Docker镜像..."
    docker-compose build --no-cache || {
        error "镜像构建失败"
        exit 1
    }
}

# 启动服务
start_services() {
    info "启动服务..."
    
    # 检查是否需要启动Redis和Nginx
    local profiles=""
    if [ "$1" == "full" ]; then
        profiles="--profile with-redis --profile with-nginx"
        info "启动完整服务（包括Redis和Nginx）..."
    elif [ "$1" == "redis" ]; then
        profiles="--profile with-redis"
        info "启动服务（包括Redis）..."
    fi
    
    docker-compose $profiles up -d || {
        error "服务启动失败"
        exit 1
    }
    
    info "等待服务就绪..."
    sleep 5
}

# 检查服务状态
check_services() {
    info "检查服务状态..."
    
    # 检查后端健康状态
    for i in {1..30}; do
        if curl -f http://localhost:8000/health &> /dev/null; then
            info "后端服务健康检查通过"
            break
        fi
        if [ $i -eq 30 ]; then
            error "后端服务健康检查失败，请查看日志: docker-compose logs backend"
            return 1
        fi
        sleep 2
    done
    
    # 检查前端
    if curl -f http://localhost:3000 &> /dev/null; then
        info "前端服务运行正常"
    else
        warn "前端服务可能未就绪，请稍后检查"
    fi
    
    docker-compose ps
}

# 显示服务信息
show_info() {
    info "========================================="
    info "部署完成！"
    info "========================================="
    echo
    info "服务访问地址："
    echo "  后端API: http://localhost:8000"
    echo "  前端界面: http://localhost:3000"
    echo "  API文档: http://localhost:8000/docs"
    echo
    info "常用命令："
    echo "  查看日志: docker-compose logs -f"
    echo "  停止服务: docker-compose stop"
    echo "  重启服务: docker-compose restart"
    echo "  查看状态: docker-compose ps"
    echo
}

# 主函数
main() {
    info "开始部署AI智能客服系统..."
    echo
    
    check_docker
    check_env
    create_dirs
    
    # 解析参数
    local mode=${1:-basic}
    
    case $mode in
        build)
            build_images
            ;;
        start|basic)
            build_images
            start_services
            init_database
            check_services
            show_info
            ;;
        full)
            build_images
            start_services full
            init_database
            check_services
            show_info
            ;;
        redis)
            build_images
            start_services redis
            init_database
            check_services
            show_info
            ;;
        init-db)
            init_database
            ;;
        status)
            docker-compose ps
            ;;
        logs)
            docker-compose logs -f
            ;;
        stop)
            docker-compose stop
            ;;
        restart)
            docker-compose restart
            ;;
        down)
            docker-compose down
            ;;
        *)
            echo "用法: $0 {basic|full|redis|build|start|init-db|status|logs|stop|restart|down}"
            echo
            echo "  basic    - 基础部署（后端+前端）"
            echo "  full     - 完整部署（后端+前端+Redis+Nginx）"
            echo "  redis    - 部署（后端+前端+Redis）"
            echo "  build    - 仅构建镜像"
            echo "  start    - 构建并启动服务"
            echo "  init-db  - 初始化数据库"
            echo "  status   - 查看服务状态"
            echo "  logs     - 查看日志"
            echo "  stop     - 停止服务"
            echo "  restart  - 重启服务"
            echo "  down     - 停止并删除容器"
            exit 1
            ;;
    esac
}

# 执行主函数
main "$@"

