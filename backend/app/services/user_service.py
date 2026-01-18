"""
用户服务 - 处理用户相关业务逻辑
"""
from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException, status
import structlog

from app.models.user import User, UserRole, UserStatus
from app.core.security import get_password_hash, verify_password, create_user_tokens
from app.schemas.user import UserCreate, UserLogin, UserUpdate

logger = structlog.get_logger()


class UserService:
    """用户服务类"""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_user(self, user_data: UserCreate) -> Dict[str, Any]:
        """创建新用户"""
        try:
            # 检查用户名是否已存在
            existing_user = await self.get_user_by_username(user_data.username)
            if existing_user:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="用户名已存在"
                )
            
            # 检查邮箱是否已存在
            if user_data.email:
                existing_email = await self.get_user_by_email(user_data.email)
                if existing_email:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="邮箱已被注册"
                    )
            
            # 创建用户
            hashed_password = get_password_hash(user_data.password)
            
            user = User(
                username=user_data.username,
                email=user_data.email,
                phone=user_data.phone,
                hashed_password=hashed_password,
                full_name=user_data.full_name,
                role=UserRole.CUSTOMER,  # 默认为客户
                status=UserStatus.ACTIVE,
                is_active=True,
                is_verified=False
            )
            
            self.db.add(user)
            await self.db.commit()
            await self.db.refresh(user)
            
            logger.info("User created successfully", user_id=user.id, username=user.username)
            
            return {
                "user": user.to_dict()
            }
            
        except HTTPException:
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error("Failed to create user", error=str(e))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="用户创建失败"
            )
    
    async def authenticate_user(self, login_data: UserLogin) -> Dict[str, Any]:
        """用户登录认证"""
        try:
            # 验证输入参数
            if not login_data.username or not login_data.username.strip():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="请输入用户名"
                )
            
            if not login_data.password or not login_data.password.strip():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="请输入密码"
                )
            
            # 获取用户
            user = await self.get_user_by_username(login_data.username.strip())
            if not user:
                logger.warning("Login attempt with non-existent username", username=login_data.username)
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="用户名不存在"
                )
            
            # 验证密码
            if not verify_password(login_data.password, user.hashed_password):
                logger.warning("Login attempt with incorrect password", username=login_data.username)
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="密码错误"
                )
            
            # 检查用户状态
            if not user.is_active or user.status != UserStatus.ACTIVE:
                logger.warning("Login attempt with inactive user", username=login_data.username)
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="账户已被禁用，请联系管理员"
                )
            
            logger.info("User authenticated successfully", user_id=user.id, username=user.username)
            
            # 生成令牌
            tokens = create_user_tokens(user.id, user.username, user.role.value)
            
            return {
                "user": user.to_dict(),
                "tokens": tokens
            }
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error("Authentication failed", error=str(e))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="登录失败，请稍后重试"
            )
    
    async def get_user_by_id(self, user_id: int) -> Optional[User]:
        """根据ID获取用户"""
        try:
            result = await self.db.execute(
                select(User).where(User.id == user_id)
            )
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error("Failed to get user by ID", user_id=user_id, error=str(e))
            return None
    
    async def get_user_by_username(self, username: str) -> Optional[User]:
        """根据用户名获取用户"""
        try:
            result = await self.db.execute(
                select(User).where(User.username == username)
            )
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error("Failed to get user by username", username=username, error=str(e))
            return None
    
    async def get_user_by_email(self, email: str) -> Optional[User]:
        """根据邮箱获取用户"""
        try:
            result = await self.db.execute(
                select(User).where(User.email == email)
            )
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error("Failed to get user by email", email=email, error=str(e))
            return None
    
    async def update_user(self, user_id: int, update_data: UserUpdate) -> User:
        """更新用户信息"""
        try:
            user = await self.get_user_by_id(user_id)
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="用户不存在"
                )
            
            # 更新字段
            update_dict = update_data.dict(exclude_unset=True)
            
            # 如果更新密码，需要加密
            if "password" in update_dict:
                update_dict["hashed_password"] = get_password_hash(update_dict.pop("password"))
            
            for field, value in update_dict.items():
                if hasattr(user, field):
                    setattr(user, field, value)
            
            await self.db.commit()
            await self.db.refresh(user)
            
            logger.info("User updated successfully", user_id=user.id)
            return user
            
        except HTTPException:
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error("Failed to update user", user_id=user_id, error=str(e))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="用户更新失败"
            )
    
    async def delete_user(self, user_id: int) -> bool:
        """删除用户（软删除）"""
        try:
            user = await self.get_user_by_id(user_id)
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="用户不存在"
                )
            
            # 软删除：设置为非活跃状态
            user.is_active = False
            user.status = UserStatus.INACTIVE
            
            await self.db.commit()
            
            logger.info("User deleted successfully", user_id=user.id)
            return True
            
        except HTTPException:
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error("Failed to delete user", user_id=user_id, error=str(e))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="用户删除失败"
            )
    
    async def change_password(self, user_id: int, old_password: str, new_password: str) -> bool:
        """修改密码"""
        try:
            user = await self.get_user_by_id(user_id)
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="用户不存在"
                )
            
            # 验证旧密码
            if not verify_password(old_password, user.hashed_password):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="原密码错误"
                )
            
            # 设置新密码
            user.hashed_password = get_password_hash(new_password)
            await self.db.commit()
            
            logger.info("Password changed successfully", user_id=user.id)
            return True
            
        except HTTPException:
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error("Failed to change password", user_id=user_id, error=str(e))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="密码修改失败"
            )
