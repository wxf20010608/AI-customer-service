"""
智能客服系统主应用入口
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
import structlog
import os
from contextlib import asynccontextmanager

from app.core.config import settings
from app.core.database import init_db
from app.core.redis_client import init_redis
from app.api.v1.api import api_router
import logging
from logging.handlers import TimedRotatingFileHandler


# 配置结构化日志
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

# Configure file logging to backend/logs
logs_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(logs_dir, exist_ok=True)
log_file_path = os.path.join(logs_dir, "backend.log")
# 新增多个日志文件路径
error_log_path = os.path.join(logs_dir, "backend_error.log")
uvicorn_access_log_path = os.path.join(logs_dir, "uvicorn_access.log")
uvicorn_error_log_path = os.path.join(logs_dir, "uvicorn_error.log")
# 统一文本日志格式（包含时间、级别、logger名、消息）
formatter_text = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")

root_logger = logging.getLogger()
# Avoid duplicate handlers on reload (主应用日志：统一为文本格式并包含时间)
existing_handler = next((h for h in root_logger.handlers if getattr(h, "baseFilename", None) == log_file_path), None)
if existing_handler:
    existing_handler.setFormatter(formatter_text)
    root_logger.setLevel(logging.INFO)
else:
    file_handler = TimedRotatingFileHandler(
        log_file_path,
        when="midnight",
        interval=1,
        backupCount=7,
        encoding="utf-8",
        utc=True,
    )
    file_handler.setFormatter(formatter_text)
    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(file_handler)

# 错误级别独立日志（文本格式，包含时间）
existing_error_handler = next((h for h in root_logger.handlers if getattr(h, "baseFilename", None) == error_log_path), None)
if existing_error_handler:
    existing_error_handler.setLevel(logging.ERROR)
    existing_error_handler.setFormatter(formatter_text)
else:
    error_file_handler = TimedRotatingFileHandler(
        error_log_path,
        when="midnight",
        interval=1,
        backupCount=14,
        encoding="utf-8",
        utc=True,
    )
    error_file_handler.setLevel(logging.ERROR)
    error_file_handler.setFormatter(formatter_text)
    root_logger.addHandler(error_file_handler)

# Uvicorn访问日志（文本格式，包含时间）
uvicorn_access_logger = logging.getLogger("uvicorn.access")
if not any(getattr(h, "baseFilename", None) == uvicorn_access_log_path for h in uvicorn_access_logger.handlers):
    uvicorn_access_handler = TimedRotatingFileHandler(
        uvicorn_access_log_path,
        when="midnight",
        interval=1,
        backupCount=7,
        encoding="utf-8",
        utc=True,
    )
    uvicorn_access_handler.setLevel(logging.INFO)
    uvicorn_access_handler.setFormatter(formatter_text)
    uvicorn_access_logger.addHandler(uvicorn_access_handler)

# Uvicorn错误日志（文本格式，包含时间）
uvicorn_error_logger = logging.getLogger("uvicorn.error")
if not any(getattr(h, "baseFilename", None) == uvicorn_error_log_path for h in uvicorn_error_logger.handlers):
    uvicorn_error_handler = TimedRotatingFileHandler(
        uvicorn_error_log_path,
        when="midnight",
        interval=1,
        backupCount=14,
        encoding="utf-8",
        utc=True,
    )
    uvicorn_error_handler.setLevel(logging.INFO)
    uvicorn_error_handler.setFormatter(formatter_text)
    uvicorn_error_logger.addHandler(uvicorn_error_handler)

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时初始化
    logger.info("正在启动智能客服系统...")
    
    # 初始化数据库
    await init_db()
    logger.info("数据库初始化完成")
    
    # 初始化Redis（可选，失败不影响启动）
    
    if settings.REDIS_ENABLED:
        try:
            await init_redis()
            logger.info("Redis连接初始化完成")
        except Exception as e:
            logger.warning(f"Redis连接失败，将在无缓存模式下运行: {str(e)}")
    else:
        logger.info("Redis已禁用，在无缓存模式下运行")
    
    # 创建上传目录
    os.makedirs(settings.UPLOAD_PATH, exist_ok=True)
    os.makedirs("logs", exist_ok=True)
    
    logger.info("智能客服系统启动完成")
    
    yield
    
    # 关闭时清理
    logger.info("正在关闭智能客服系统...")


def create_application() -> FastAPI:
    """创建FastAPI应用实例"""
    
    app = FastAPI(
        title="AI多模态客服系统",
        description="基于LangChain和LangGraph的智能客服系统",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan
    )
    
    # 添加CORS中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # 添加可信主机中间件
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["*"]  # 生产环境应该限制具体域名
    )
    
    # 静态文件服务 - 挂载上传文件目录
    # 支持多个可能的路径（开发环境和Docker环境）
    upload_paths = [
        "uploads",  # 相对路径（开发环境）
        "backend/uploads",  # backend目录下的uploads
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads"),  # 绝对路径
    ]
    
    for upload_path in upload_paths:
        abs_path = os.path.abspath(upload_path)
        if os.path.exists(abs_path):
            logger.info(f"挂载静态文件目录: {abs_path} -> /uploads")
            try:
                app.mount("/uploads", StaticFiles(directory=abs_path), name="uploads")
                break
            except Exception as e:
                logger.warning(f"挂载静态文件目录失败 ({abs_path}): {e}")
    else:
        logger.warning("未找到uploads目录，静态文件服务未启用")
    
    # 注册API路由
    app.include_router(api_router, prefix="/api/v1")
    
    @app.get("/")
    async def root():
        """根路径健康检查"""
        return {
            "message": "AI多模态客服系统运行正常",
            "version": "1.0.0",
            "status": "healthy"
        }
    
    @app.get("/health")
    async def health_check():
        """健康检查端点"""
        return {"status": "healthy", "service": "ai-customer-service"}
    
    return app


# 创建应用实例
app = create_application()


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower()
    )
