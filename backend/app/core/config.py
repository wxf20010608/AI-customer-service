"""
应用配置管理
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import validator
from typing import List, Optional
import os
from pathlib import Path


class Settings(BaseSettings):
    """应用配置类"""
    
    # 基础配置
    PROJECT_NAME: str = "AI多模态客服系统"
    VERSION: str = "1.0.0"
    DEBUG: bool = True
    SECRET_KEY: str = "your-secret-key-change-in-production"
    
    # 服务器配置
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # CORS配置
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:8080"]
    
    # 数据库配置 - 使用SQLite（使用backend/data目录）
    DATABASE_URL: str = "sqlite+aiosqlite:///./backend/data/ai_customer.db"
    DATABASE_ECHO: bool = False
    
    # Redis配置（可选）
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_ENABLED: bool = False  # 默认不启用Redis
    CACHE_TTL: int = 3600  # 缓存过期时间(秒)
    
    # AI模型配置 - API调用方式
    MODEL_API_TYPE: str = "dashscope"  # openai, dashscope, zhipu
    MODEL_API_KEY: str = "sk-2d97e31b3c1a449f92b262c6861f8a74"  # API密钥
    MODEL_NAME: str = "qwen-turbo"  # 文本模型名称
    VISION_MODEL_NAME: str = "qwen-vl-max"  # 多模态模型名称（支持图片）
    MODEL_API_BASE: Optional[str] = None  # 自定义API地址
    MODEL_MAX_LENGTH: int = 2048
    MODEL_TEMPERATURE: float = 0.7
    
    # 文件上传配置
    MAX_FILE_SIZE: int = 10 * 1024 * 1024  # 10MB
    UPLOAD_PATH: str = "./uploads"
    ALLOWED_FILE_TYPES: List[str] = [
        "image/jpeg", "image/png", "image/gif", "image/webp",
        "audio/wav", "audio/mp3", "audio/ogg",
        "application/pdf", "text/plain"
    ]
    
    # OCR配置
    TESSERACT_CMD: str = "/usr/bin/tesseract"
    
    # 语音识别配置（国内服务）
    SPEECH_RECOGNITION_TYPE: str = "dashscope"  # dashscope（阿里云，推荐，国内网）, offline（离线Sphinx）, baidu（百度）, xfyun（讯飞）
    # 阿里云语音识别配置（使用DashScope API，与MODEL_API_KEY相同）
    USE_DASHSCOPE_VPC: bool = False  # 是否使用阿里云VPC内网端点（需要配置VPC私有端点）
    DASHSCOPE_VPC_ENDPOINT: Optional[str] = None  # VPC内网端点（如果配置了VPC，请填写完整的VPC私有端点URL）
    # 说明：DashScope公网端点是统一的 dashscope.aliyuncs.com，在国内访问会自动走国内网络
    # 如果使用VPC，需要配置 DASHSCOPE_VPC_ENDPOINT 为VPC私有端点（格式：https://dashscope-vpc.cn-{region}.aliyuncs.com）
    # 百度语音识别配置（如果需要）
    BAIDU_SPEECH_API_KEY: Optional[str] = None
    BAIDU_SPEECH_SECRET_KEY: Optional[str] = None
    BAIDU_SPEECH_APP_ID: Optional[str] = None
    
    # 日志配置
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "./logs/app.log"
    
    # 业务配置
    MAX_CONVERSATION_HISTORY: int = 50
    DEFAULT_LANGUAGE: str = "zh-CN"
    
    # JWT配置
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7天
    
    @validator("CORS_ORIGINS", pre=True)
    def assemble_cors_origins(cls, v):
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, (list, str)):
            return v
        raise ValueError(v)
    
    @validator("UPLOAD_PATH")
    def create_upload_path(cls, v):
        Path(v).mkdir(parents=True, exist_ok=True)
        return v
    
    # 兼容带BOM的UTF-8（utf-8-sig），避免 .env 用UTF-16/GBK引发解析错误
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8-sig",
        case_sensitive=True,
        extra="ignore"
    )


# 创建全局配置实例
settings = Settings()


# 数据库配置
class DatabaseConfig:
    """数据库连接配置"""
    
    @staticmethod
    def _resolve_sqlite_path(url: str) -> str:
        """解析SQLite数据库路径，将相对路径转换为绝对路径（基于项目根目录）"""
        if url.startswith('sqlite'):
            # 提取文件路径部分
            if ':///' in url:
                # sqlite:///./backend/data/ai_customer.db 或 sqlite+aiosqlite:///./backend/data/ai_customer.db
                parts = url.split(':///', 1)
                scheme = parts[0]  # sqlite 或 sqlite+aiosqlite
                db_path = parts[1] if len(parts) > 1 else ''
                
                # 如果是相对路径，转换为基于项目根目录的绝对路径
                if db_path.startswith('./') or (not os.path.isabs(db_path) and not db_path.startswith(':')):
                    # 获取项目根目录（config.py 在 backend/app/core/，向上三级到项目根目录）
                    current_file = Path(__file__).resolve()
                    # backend/app/core/config.py -> 项目根目录
                    # current_file = D:/.../backend/app/core/config.py
                    # parent.parent.parent.parent = D:/.../ (项目根目录)
                    project_root = current_file.parent.parent.parent.parent
                    
                    # 清理路径，移除 ./ 前缀
                    relative_path = db_path.lstrip('./').lstrip('/')
                    
                    # 构建绝对路径：项目根目录/backend/data/ai_customer.db
                    abs_db_path = (project_root / relative_path).resolve()
                    
                    # 确保目录存在
                    abs_db_path.parent.mkdir(parents=True, exist_ok=True)
                    
                    # 使用绝对路径，SQLite需要3个斜杠表示绝对路径
                    # Windows路径需要转换为正斜杠（SQLite支持）
                    path_str = abs_db_path.as_posix()  # 使用正斜杠
                    return f"{scheme}:///{path_str}"
            
            elif '://' in url and not url.startswith('sqlite:///'):
                # sqlite:///absolute/path 格式
                return url
        
        return url
    
    @staticmethod
    def get_database_url() -> str:
        """获取同步数据库URL"""
        url = settings.DATABASE_URL
        # 将aiosqlite转换为同步sqlite
        if "+aiosqlite" in url:
            url = url.replace("+aiosqlite", "")
        # 解析SQLite路径
        url = DatabaseConfig._resolve_sqlite_path(url)
        return url
    
    @staticmethod
    def get_async_database_url() -> str:
        """获取异步数据库URL"""
        url = settings.DATABASE_URL
        # 确保使用异步驱动
        if url.startswith("sqlite:") and "+aiosqlite" not in url:
            url = url.replace("sqlite:", "sqlite+aiosqlite:", 1)
        if url.startswith("mysql+pymysql://"):
            url = url.replace("mysql+pymysql://", "mysql+aiomysql://")
        # 解析SQLite路径
        url = DatabaseConfig._resolve_sqlite_path(url)
        return url


# Redis配置
class RedisConfig:
    """Redis连接配置"""
    
    @staticmethod
    def get_redis_url() -> str:
        return settings.REDIS_URL
    
    @staticmethod
    def get_redis_config() -> dict:
        """获取Redis连接配置"""
        return {
            "url": settings.REDIS_URL,
            "encoding": "utf-8",
            "decode_responses": True,
            "socket_timeout": 5,
            "socket_connect_timeout": 5,
            "retry_on_timeout": True,
            "health_check_interval": 30
        }


# AI模型配置
class AIConfig:
    """AI模型配置"""
    
    @staticmethod
    def get_model_config() -> dict:
        """获取模型配置"""
        return {
            "api_type": settings.MODEL_API_TYPE,
            "api_key": settings.MODEL_API_KEY,
            "model_name": settings.MODEL_NAME,
            "api_base": settings.MODEL_API_BASE,
            "max_length": settings.MODEL_MAX_LENGTH,
            "temperature": settings.MODEL_TEMPERATURE,
            "top_p": 0.9,
        }
    
    @staticmethod
    def get_embedding_config() -> dict:
        """获取Embedding配置"""
        return {
            "model_name": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
            "device": "cpu"
        }
