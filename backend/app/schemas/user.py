"""
用户相关数据模式
"""
from pydantic import BaseModel, Field, EmailStr
from typing import Optional
from datetime import datetime
from enum import Enum

from .base import TimestampMixin


class UserRoleEnum(str, Enum):
    """用户角色枚举"""
    ADMIN = "admin"
    AGENT = "agent"
    CUSTOMER = "customer"


class UserStatusEnum(str, Enum):
    """用户状态枚举"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    BANNED = "banned"


class UserBase(BaseModel):
    """用户基础模式"""
    username: str = Field(..., min_length=3, max_length=50, description="用户名")
    email: Optional[EmailStr] = Field(default=None, description="邮箱")
    full_name: Optional[str] = Field(default=None, max_length=100, description="全名")
    phone: Optional[str] = Field(default=None, max_length=20, description="手机号")


class UserCreate(UserBase):
    """创建用户"""
    password: str = Field(..., min_length=6, max_length=100, description="密码")
    role: UserRoleEnum = Field(default=UserRoleEnum.CUSTOMER, description="角色")


class UserUpdate(BaseModel):
    """更新用户"""
    email: Optional[EmailStr] = Field(default=None, description="邮箱")
    full_name: Optional[str] = Field(default=None, max_length=100, description="全名")
    phone: Optional[str] = Field(default=None, max_length=20, description="手机号")
    password: Optional[str] = Field(default=None, min_length=6, max_length=100, description="密码")
    status: Optional[UserStatusEnum] = Field(default=None, description="状态")
    avatar: Optional[str] = Field(default=None, description="头像URL")


class UserResponse(BaseModel, TimestampMixin):
    """用户响应"""
    id: int = Field(description="用户ID")
    username: str = Field(description="用户名")
    email: Optional[str] = Field(default=None, description="邮箱")
    full_name: Optional[str] = Field(default=None, description="全名")
    phone: Optional[str] = Field(default=None, description="手机号")
    role: UserRoleEnum = Field(description="角色")
    status: UserStatusEnum = Field(description="状态")
    avatar: Optional[str] = Field(default=None, description="头像URL")
    last_login: Optional[datetime] = Field(default=None, description="最后登录时间")
    
    class Config:
        from_attributes = True


class UserLogin(BaseModel):
    """用户登录"""
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")


class UserLoginResponse(BaseModel):
    """登录响应"""
    access_token: str = Field(description="访问令牌")
    token_type: str = Field(default="bearer", description="令牌类型")
    user: UserResponse = Field(description="用户信息")
    expires_in: int = Field(description="过期时间(秒)")


class PasswordChange(BaseModel):
    """修改密码"""
    old_password: str = Field(..., description="旧密码")
    new_password: str = Field(..., min_length=6, max_length=100, description="新密码")


class PasswordReset(BaseModel):
    """重置密码"""
    email: EmailStr = Field(..., description="邮箱")


class UserProfile(UserResponse):
    """用户详细资料"""
    conversation_count: int = Field(default=0, description="对话数量")
    message_count: int = Field(default=0, description="消息数量")
    total_tokens: int = Field(default=0, description="总Token数")

