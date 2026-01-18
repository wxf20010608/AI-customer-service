#!/bin/bash

# Docker容器启动脚本

set -e

# 等待数据库就绪（如果使用外部数据库）
wait_for_db() {
    if [ -n "$MYSQL_HOST" ]; then
        echo "等待MySQL就绪..."
        until nc -z "$MYSQL_HOST" "$MYSQL_PORT"; do
            echo "等待MySQL ($MYSQL_HOST:$MYSQL_PORT)..."
            sleep 2
        done
        echo "MySQL已就绪"
    fi
}

# 等待Redis就绪（如果启用）
wait_for_redis() {
    if [ "$REDIS_ENABLED" = "True" ] || [ "$REDIS_ENABLED" = "true" ]; then
        echo "等待Redis就绪..."
        until nc -z redis 6379; do
            echo "等待Redis..."
            sleep 2
        done
        echo "Redis已就绪"
    fi
}

# 初始化数据库（如果需要）
init_database_if_needed() {
    if [ ! -f /app/data/ai_customer.db ]; then
        echo "数据库文件不存在，初始化数据库..."
        python scripts/init_db_simple.py
    fi
}

# 主逻辑
main() {
    echo "启动智能客服系统后端服务..."
    
    wait_for_db
    wait_for_redis
    init_database_if_needed
    
    # 执行传入的命令
    exec "$@"
}

main "$@"

