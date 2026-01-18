"""
数据库连接和会话管理
"""
from sqlalchemy import create_engine, MetaData
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from typing import Generator, AsyncGenerator
import structlog
import os

from app.core.config import settings, DatabaseConfig

logger = structlog.get_logger()

# 同步数据库引擎
# SQLite不支持pool_size和max_overflow参数
if DatabaseConfig.get_database_url().startswith('sqlite'):
    engine = create_engine(
        DatabaseConfig.get_database_url(),
        echo=settings.DATABASE_ECHO,
        connect_args={"check_same_thread": False}  # SQLite特定配置
    )
else:
    engine = create_engine(
        DatabaseConfig.get_database_url(),
        echo=settings.DATABASE_ECHO,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=20,
        max_overflow=30
    )

# 异步数据库引擎
# SQLite不支持pool_size和max_overflow参数
if DatabaseConfig.get_async_database_url().startswith('sqlite'):
    async_engine = create_async_engine(
        DatabaseConfig.get_async_database_url(),
        echo=settings.DATABASE_ECHO,
        connect_args={"check_same_thread": False}  # SQLite特定配置
    )
else:
    async_engine = create_async_engine(
        DatabaseConfig.get_async_database_url(),
        echo=settings.DATABASE_ECHO,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=20,
        max_overflow=30
    )

# 会话工厂
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False
)

# 数据库模型基类
Base = declarative_base()

# 元数据
metadata = MetaData()


def get_db() -> Generator[Session, None, None]:
    """获取同步数据库会话"""
    db = SessionLocal()
    try:
        yield db
    except Exception as e:
        logger.error("数据库会话错误", error=str(e))
        db.rollback()
        raise
    finally:
        db.close()


async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """获取异步数据库会话"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception as e:
            logger.error("异步数据库会话错误", error=str(e))
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """初始化数据库"""
    try:
        # 确保数据库目录存在
        db_url = DatabaseConfig.get_database_url()
        if db_url.startswith('sqlite'):
            # 从URL提取文件路径（已经通过DatabaseConfig解析为绝对路径）
            if ':///' in db_url:
                db_path = db_url.split(':///', 1)[1]
                # 如果是Windows路径，处理驱动器字母后的冒号
                if ':' in db_path and len(db_path) > 1 and db_path[1] == ':':
                    # Windows绝对路径，直接使用
                    db_path = db_path.replace('/', '\\') if os.name == 'nt' else db_path
                else:
                    # Unix路径
                    db_path = '/' + db_path if not db_path.startswith('/') else db_path
                
                db_dir = os.path.dirname(db_path)
                if db_dir and not os.path.exists(db_dir):
                    os.makedirs(db_dir, exist_ok=True)
                    logger.info(f"创建数据库目录: {db_dir}")
                
                logger.info(f"使用数据库文件: {db_path}")
        
        # 创建所有表（checkfirst=True会检查表是否已存在）
        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, checkfirst=True)
        
        logger.info("数据库表创建成功")
        
        # 可以在这里添加初始数据
        await create_initial_data()
        
    except Exception as e:
        logger.error("数据库初始化失败", error=str(e), exc_info=True)
        raise


async def create_initial_data():
    """创建初始数据"""
    try:
        async with AsyncSessionLocal() as session:
            # 这里可以添加初始数据创建逻辑
            # 例如：创建默认管理员用户、系统配置等
            
            # 示例：检查是否需要创建初始数据
            # result = await session.execute(select(User).where(User.is_admin == True))
            # if not result.first():
            #     # 创建默认管理员
            #     pass
            
            await session.commit()
            logger.info("初始数据创建完成")
            
    except Exception as e:
        logger.error("初始数据创建失败", error=str(e))


class DatabaseManager:
    """数据库管理器"""
    
    def __init__(self):
        self.engine = engine
        self.async_engine = async_engine
        self.session_local = SessionLocal
        self.async_session_local = AsyncSessionLocal
    
    async def health_check(self) -> bool:
        """数据库健康检查"""
        try:
            async with self.async_session_local() as session:
                await session.execute("SELECT 1")
                return True
        except Exception as e:
            logger.error("数据库健康检查失败", error=str(e))
            return False
    
    async def close_connections(self):
        """关闭数据库连接"""
        try:
            await self.async_engine.dispose()
            self.engine.dispose()
            logger.info("数据库连接已关闭")
        except Exception as e:
            logger.error("关闭数据库连接失败", error=str(e))


# 全局数据库管理器实例
db_manager = DatabaseManager()
