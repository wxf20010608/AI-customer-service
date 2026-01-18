"""
FastAPI依赖项 - 认证和权限控制
"""
from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from app.core.database import get_async_db
from app.core.security import verify_token, get_current_user_id
from app.models.user import User, UserRole
from app.services.user_service import UserService

logger = structlog.get_logger()

# HTTP Bearer认证
security = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_async_db)
) -> Optional[User]:
    """获取当前登录用户"""
    if not credentials:
        return None
    
    try:
        # 验证token
        user_id = get_current_user_id(credentials.credentials)
        
        # 获取用户信息
        user_service = UserService(db)
        user = await user_service.get_user_by_id(user_id)
        
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="用户不存在或已被禁用"
            )
        
        return user
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get current user", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="认证失败"
        )


async def require_auth(
    current_user: Optional[User] = Depends(get_current_user)
) -> User:
    """要求用户登录"""
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="需要登录",
            headers={"WWW-Authenticate": "Bearer"}
        )
    return current_user


async def require_admin(
    current_user: User = Depends(require_auth)
) -> User:
    """要求管理员权限"""
    if not current_user.is_admin():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限"
        )
    return current_user


async def require_agent_or_admin(
    current_user: User = Depends(require_auth)
) -> User:
    """要求客服或管理员权限"""
    if not current_user.can_access_admin():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要客服或管理员权限"
        )
    return current_user


class OptionalAuth:
    """可选认证装饰器"""
    
    def __init__(self, required: bool = False):
        self.required = required
    
    async def __call__(
        self,
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
        db: AsyncSession = Depends(get_async_db)
    ) -> Optional[User]:
        if not credentials:
            if self.required:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="需要登录",
                    headers={"WWW-Authenticate": "Bearer"}
                )
            return None
        
        return await get_current_user(credentials, db)


# 可选认证实例
optional_auth = OptionalAuth(required=False)
required_auth = OptionalAuth(required=True)
