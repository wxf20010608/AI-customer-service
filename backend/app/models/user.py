"""
用户模型
"""
from sqlalchemy import Column, String, Boolean, Text, Enum
from sqlalchemy.orm import relationship
import enum

from .base import BaseModel


class UserRole(enum.Enum):
    """用户角色枚举"""
    ADMIN = "admin"
    CUSTOMER = "customer"
    AGENT = "agent"


class UserStatus(enum.Enum):
    """用户状态枚举"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    BANNED = "banned"


class User(BaseModel):
    """用户模型"""
    
    __tablename__ = "users"
    
    # 基本信息
    username = Column(
        String(50),
        unique=True,
        index=True,
        nullable=False,
        comment="用户名"
    )
    
    email = Column(
        String(100),
        unique=True,
        index=True,
        nullable=True,
        comment="邮箱"
    )
    
    phone = Column(
        String(20),
        unique=True,
        index=True,
        nullable=True,
        comment="手机号"
    )
    
    hashed_password = Column(
        String(255),
        nullable=False,
        comment="加密密码"
    )
    
    # 个人信息
    full_name = Column(
        String(100),
        nullable=True,
        comment="真实姓名"
    )
    
    avatar = Column(
        String(255),
        nullable=True,
        comment="头像URL"
    )
    
    # 角色和状态
    role = Column(
        Enum(UserRole),
        default=UserRole.CUSTOMER,
        nullable=False,
        comment="用户角色"
    )
    
    status = Column(
        Enum(UserStatus),
        default=UserStatus.ACTIVE,
        nullable=False,
        comment="用户状态"
    )
    
    # 权限
    is_active = Column(
        Boolean,
        default=True,
        nullable=False,
        comment="是否激活"
    )
    
    is_verified = Column(
        Boolean,
        default=False,
        nullable=False,
        comment="是否已验证"
    )
    
    # 额外信息
    bio = Column(
        Text,
        nullable=True,
        comment="个人简介"
    )
    
    preferences = Column(
        Text,
        nullable=True,
        comment="用户偏好设置(JSON)"
    )
    
    # 关联关系
    conversations = relationship(
        "Conversation",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<User(id={self.id}, username='{self.username}', role='{self.role.value}')>"
    
    def is_admin(self) -> bool:
        """检查是否为管理员"""
        return self.role == UserRole.ADMIN
    
    def is_customer(self) -> bool:
        """检查是否为客户"""
        return self.role == UserRole.CUSTOMER
    
    def is_agent(self) -> bool:
        """检查是否为客服"""
        return self.role == UserRole.AGENT
    
    def can_access_admin(self) -> bool:
        """检查是否可以访问管理功能"""
        return self.role in [UserRole.ADMIN, UserRole.AGENT] and self.is_active
    
    def to_dict(self, exclude_fields=None):
        """转换为字典，排除敏感信息"""
        exclude_fields = exclude_fields or ["hashed_password"]
        return super().to_dict(exclude_fields)
