"""
Redis客户端管理
"""
import redis.asyncio as redis
import json
from typing import Any, Optional, Union, Dict
import structlog
from datetime import timedelta

from app.core.config import settings, RedisConfig

logger = structlog.get_logger()


class RedisClient:
    """Redis客户端封装"""
    
    def __init__(self):
        self.redis_pool = None
        self.redis_client = None
    
    async def init_redis(self):
        """初始化Redis连接"""
        try:
            config = RedisConfig.get_redis_config()
            self.redis_pool = redis.ConnectionPool.from_url(**config)
            self.redis_client = redis.Redis(connection_pool=self.redis_pool)
            
            # 测试连接
            await self.redis_client.ping()
            logger.info("Redis连接初始化成功")
            
        except Exception as e:
            logger.error("Redis连接初始化失败", error=str(e))
            raise
    
    async def close(self):
        """关闭Redis连接"""
        if self.redis_client:
            await self.redis_client.close()
        if self.redis_pool:
            await self.redis_pool.disconnect()
        logger.info("Redis连接已关闭")
    
    async def health_check(self) -> bool:
        """Redis健康检查"""
        try:
            if self.redis_client:
                await self.redis_client.ping()
                return True
            return False
        except Exception as e:
            logger.error("Redis健康检查失败", error=str(e))
            return False
    
    async def set(
        self, 
        key: str, 
        value: Any, 
        expire: Optional[int] = None,
        serialize: bool = True
    ) -> bool:
        """设置缓存值"""
        try:
            if serialize and not isinstance(value, (str, bytes)):
                value = json.dumps(value, ensure_ascii=False)
            
            expire = expire or settings.CACHE_TTL
            result = await self.redis_client.set(key, value, ex=expire)
            return bool(result)
            
        except Exception as e:
            logger.error("Redis设置值失败", key=key, error=str(e))
            return False
    
    async def get(
        self, 
        key: str, 
        deserialize: bool = True
    ) -> Optional[Any]:
        """获取缓存值"""
        try:
            value = await self.redis_client.get(key)
            if value is None:
                return None
            
            if deserialize:
                try:
                    return json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    return value.decode('utf-8') if isinstance(value, bytes) else value
            
            return value.decode('utf-8') if isinstance(value, bytes) else value
            
        except Exception as e:
            logger.error("Redis获取值失败", key=key, error=str(e))
            return None
    
    async def delete(self, key: str) -> bool:
        """删除缓存值"""
        try:
            result = await self.redis_client.delete(key)
            return bool(result)
        except Exception as e:
            logger.error("Redis删除值失败", key=key, error=str(e))
            return False
    
    async def exists(self, key: str) -> bool:
        """检查键是否存在"""
        try:
            result = await self.redis_client.exists(key)
            return bool(result)
        except Exception as e:
            logger.error("Redis检查键存在失败", key=key, error=str(e))
            return False
    
    async def expire(self, key: str, seconds: int) -> bool:
        """设置键过期时间"""
        try:
            result = await self.redis_client.expire(key, seconds)
            return bool(result)
        except Exception as e:
            logger.error("Redis设置过期时间失败", key=key, error=str(e))
            return False
    
    async def ttl(self, key: str) -> int:
        """获取键剩余过期时间"""
        try:
            return await self.redis_client.ttl(key)
        except Exception as e:
            logger.error("Redis获取TTL失败", key=key, error=str(e))
            return -1
    
    async def hset(self, name: str, mapping: Dict[str, Any]) -> bool:
        """设置哈希表"""
        try:
            # 序列化值
            serialized_mapping = {}
            for k, v in mapping.items():
                if isinstance(v, (dict, list)):
                    serialized_mapping[k] = json.dumps(v, ensure_ascii=False)
                else:
                    serialized_mapping[k] = str(v)
            
            result = await self.redis_client.hset(name, mapping=serialized_mapping)
            return bool(result)
        except Exception as e:
            logger.error("Redis设置哈希表失败", name=name, error=str(e))
            return False
    
    async def hget(self, name: str, key: str) -> Optional[Any]:
        """获取哈希表值"""
        try:
            value = await self.redis_client.hget(name, key)
            if value is None:
                return None
            
            value = value.decode('utf-8') if isinstance(value, bytes) else value
            
            # 尝试反序列化
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
                
        except Exception as e:
            logger.error("Redis获取哈希表值失败", name=name, key=key, error=str(e))
            return None
    
    async def hgetall(self, name: str) -> Dict[str, Any]:
        """获取整个哈希表"""
        try:
            result = await self.redis_client.hgetall(name)
            if not result:
                return {}
            
            # 反序列化所有值
            deserialized = {}
            for k, v in result.items():
                key = k.decode('utf-8') if isinstance(k, bytes) else k
                value = v.decode('utf-8') if isinstance(v, bytes) else v
                
                try:
                    deserialized[key] = json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    deserialized[key] = value
            
            return deserialized
            
        except Exception as e:
            logger.error("Redis获取哈希表失败", name=name, error=str(e))
            return {}
    
    async def lpush(self, key: str, *values: Any) -> int:
        """列表左侧推入"""
        try:
            serialized_values = []
            for value in values:
                if isinstance(value, (dict, list)):
                    serialized_values.append(json.dumps(value, ensure_ascii=False))
                else:
                    serialized_values.append(str(value))
            
            return await self.redis_client.lpush(key, *serialized_values)
        except Exception as e:
            logger.error("Redis列表推入失败", key=key, error=str(e))
            return 0
    
    async def lrange(self, key: str, start: int = 0, end: int = -1) -> list:
        """获取列表范围"""
        try:
            result = await self.redis_client.lrange(key, start, end)
            if not result:
                return []
            
            # 反序列化
            deserialized = []
            for item in result:
                value = item.decode('utf-8') if isinstance(item, bytes) else item
                try:
                    deserialized.append(json.loads(value))
                except (json.JSONDecodeError, TypeError):
                    deserialized.append(value)
            
            return deserialized
            
        except Exception as e:
            logger.error("Redis获取列表范围失败", key=key, error=str(e))
            return []
    
    async def ltrim(self, key: str, start: int, end: int) -> bool:
        """修剪列表"""
        try:
            result = await self.redis_client.ltrim(key, start, end)
            return bool(result)
        except Exception as e:
            logger.error("Redis修剪列表失败", key=key, error=str(e))
            return False


# 全局Redis客户端实例
redis_client = RedisClient()


async def init_redis():
    """初始化Redis连接"""
    await redis_client.init_redis()


async def get_redis() -> RedisClient:
    """获取Redis客户端"""
    return redis_client


# 缓存装饰器
def cache_result(key_prefix: str, expire: int = None):
    """缓存结果装饰器"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # 生成缓存键
            cache_key = f"{key_prefix}:{hash(str(args) + str(kwargs))}"
            
            # 尝试从缓存获取
            cached_result = await redis_client.get(cache_key)
            if cached_result is not None:
                return cached_result
            
            # 执行函数
            result = await func(*args, **kwargs)
            
            # 缓存结果
            await redis_client.set(cache_key, result, expire)
            
            return result
        return wrapper
    return decorator
