"""
对话和消息模型
"""
from sqlalchemy import Column, String, Text, Integer, ForeignKey, Enum, JSON, Float
from sqlalchemy.orm import relationship
import enum
from typing import Dict, Any, Optional

from .base import BaseModel


class ConversationStatus(enum.Enum):
    """对话状态枚举"""
    ACTIVE = "active"
    CLOSED = "closed"
    PENDING = "pending"
    RESOLVED = "resolved"


class MessageType(enum.Enum):
    """消息类型枚举"""
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    FILE = "file"
    SYSTEM = "system"


class MessageRole(enum.Enum):
    """消息角色枚举"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class Conversation(BaseModel):
    """对话模型"""
    
    __tablename__ = "conversations"
    
    # 基本信息
    title = Column(
        String(200),
        nullable=True,
        comment="对话标题"
    )
    
    session_id = Column(
        String(100),
        unique=True,
        index=True,
        nullable=False,
        comment="会话ID"
    )
    
    # 关联用户
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        comment="用户ID"
    )
    
    # 状态信息
    status = Column(
        Enum(ConversationStatus),
        default=ConversationStatus.ACTIVE,
        nullable=False,
        comment="对话状态"
    )
    
    # 业务信息
    intent = Column(
        String(100),
        nullable=True,
        comment="识别的意图"
    )
    
    category = Column(
        String(50),
        nullable=True,
        comment="对话分类"
    )
    
    priority = Column(
        Integer,
        default=1,
        comment="优先级(1-5)"
    )
    
    # 统计信息
    message_count = Column(
        Integer,
        default=0,
        comment="消息数量"
    )
    
    satisfaction_score = Column(
        Float,
        nullable=True,
        comment="满意度评分"
    )
    
    # 元数据
    meta_data = Column(
        JSON,
        nullable=True,
        comment="额外元数据"
    )
    
    # 关联关系
    user = relationship("User", back_populates="conversations")
    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at"
    )
    
    def __repr__(self):
        return f"<Conversation(id={self.id}, session_id='{self.session_id}', status='{self.status.value}')>"
    
    def add_message_count(self):
        """增加消息计数"""
        self.message_count += 1
    
    def get_last_messages(self, limit: int = 10) -> list:
        """获取最近的消息"""
        return self.messages[-limit:] if self.messages else []


class Message(BaseModel):
    """消息模型"""
    
    __tablename__ = "messages"
    
    # 关联对话
    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id"),
        nullable=False,
        comment="对话ID"
    )
    
    # 消息内容
    content = Column(
        Text,
        nullable=False,
        comment="消息内容"
    )
    
    # 消息类型和角色
    message_type = Column(
        Enum(MessageType),
        default=MessageType.TEXT,
        nullable=False,
        comment="消息类型"
    )
    
    role = Column(
        Enum(MessageRole),
        nullable=False,
        comment="消息角色"
    )
    
    # 文件信息
    file_url = Column(
        String(500),
        nullable=True,
        comment="文件URL"
    )
    
    file_name = Column(
        String(255),
        nullable=True,
        comment="文件名"
    )
    
    file_size = Column(
        Integer,
        nullable=True,
        comment="文件大小(字节)"
    )
    
    # AI处理信息
    intent = Column(
        String(100),
        nullable=True,
        comment="识别的意图"
    )
    
    confidence = Column(
        Float,
        nullable=True,
        comment="置信度"
    )
    
    processing_time = Column(
        Float,
        nullable=True,
        comment="处理时间(秒)"
    )
    
    # 元数据
    meta_data = Column(
        JSON,
        nullable=True,
        comment="额外元数据"
    )
    
    # 关联关系
    conversation = relationship("Conversation", back_populates="messages")
    
    def __repr__(self):
        return f"<Message(id={self.id}, role='{self.role.value}', type='{self.message_type.value}')>"
    
    def is_user_message(self) -> bool:
        """检查是否为用户消息"""
        return self.role == MessageRole.USER
    
    def is_assistant_message(self) -> bool:
        """检查是否为助手消息"""
        return self.role == MessageRole.ASSISTANT
    
    def is_system_message(self) -> bool:
        """检查是否为系统消息"""
        return self.role == MessageRole.SYSTEM
    
    def has_file(self) -> bool:
        """检查是否包含文件"""
        return self.file_url is not None
    
    def get_metadata(self, key: str, default: Any = None) -> Any:
        """获取元数据值"""
        if not self.metadata:
            return default
        return self.metadata.get(key, default)
    
    def set_metadata(self, key: str, value: Any):
        """设置元数据值"""
        if not self.metadata:
            self.metadata = {}
        self.metadata[key] = value
