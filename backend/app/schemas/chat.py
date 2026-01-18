"""
聊天相关数据模式
"""
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum

from .base import TimestampMixin


class MessageTypeEnum(str, Enum):
    """消息类型枚举"""
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    FILE = "file"
    SYSTEM = "system"


class MessageRoleEnum(str, Enum):
    """消息角色枚举"""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ConversationStatusEnum(str, Enum):
    """对话状态枚举"""
    ACTIVE = "active"
    CLOSED = "closed"
    PENDING = "pending"
    RESOLVED = "resolved"


class ChatRequest(BaseModel):
    """聊天请求"""
    message: Optional[str] = Field(default="", min_length=0, max_length=2000, description="用户消息")
    session_id: str = Field(..., description="会话ID")
    user_id: Optional[int] = Field(default=None, description="用户ID")
    intent: Optional[str] = Field(default=None, description="显式意图(可选)")
    context: Optional[Dict[str, Any]] = Field(default=None, description="上下文信息")


class ChatResponse(BaseModel):
    """聊天响应"""
    message_id: int = Field(description="消息ID")
    user_message_id: Optional[int] = Field(default=None, description="用户消息ID")
    response: str = Field(description="AI响应内容")
    intent: Optional[str] = Field(default=None, description="识别的意图")
    intent_label: Optional[str] = Field(default=None, description="意图的中文标签（后端统一管理）")
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="置信度")
    session_id: str = Field(description="会话ID")
    processing_time: float = Field(description="处理时间(秒)")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    file_url: Optional[str] = Field(default=None, description="文件URL（文件上传时返回）")
    file_name: Optional[str] = Field(default=None, description="文件名（文件上传时返回）")


class MessageResponse(BaseModel, TimestampMixin):
    """消息响应"""
    id: int = Field(description="消息ID")
    conversation_id: int = Field(description="对话ID")
    content: str = Field(description="消息内容")
    message_type: MessageTypeEnum = Field(description="消息类型")
    role: MessageRoleEnum = Field(description="消息角色")
    
    # 文件信息
    file_url: Optional[str] = Field(default=None, description="文件URL")
    file_name: Optional[str] = Field(default=None, description="文件名")
    file_size: Optional[int] = Field(default=None, description="文件大小")
    
    # AI处理信息
    intent: Optional[str] = Field(default=None, description="识别的意图")
    intent_label: Optional[str] = Field(default=None, description="意图的中文标签（后端统一管理）")
    confidence: Optional[float] = Field(default=None, description="置信度")
    processing_time: Optional[float] = Field(default=None, description="处理时间")
    
    # 元数据
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="元数据")
    
    class Config:
        from_attributes = True


class ConversationResponse(BaseModel, TimestampMixin):
    """对话响应"""
    id: int = Field(description="对话ID")
    title: Optional[str] = Field(default=None, description="对话标题")
    session_id: str = Field(description="会话ID")
    user_id: Optional[int] = Field(default=None, description="用户ID")
    status: ConversationStatusEnum = Field(description="对话状态")
    
    # 业务信息
    intent: Optional[str] = Field(default=None, description="主要意图")
    intent_label: Optional[str] = Field(default=None, description="意图的中文标签（后端统一管理）")
    category: Optional[str] = Field(default=None, description="对话分类")
    priority: int = Field(default=1, description="优先级")
    
    # 统计信息
    message_count: int = Field(default=0, description="消息数量")
    satisfaction_score: Optional[float] = Field(default=None, description="满意度评分")
    
    # 元数据
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="元数据")
    
    class Config:
        from_attributes = True


class ConversationCreate(BaseModel):
    """创建对话"""
    session_id: str = Field(..., description="会话ID")
    user_id: Optional[int] = Field(default=None, description="用户ID")
    title: Optional[str] = Field(default=None, description="对话标题")


class ConversationUpdate(BaseModel):
    """更新对话"""
    title: Optional[str] = Field(default=None, description="对话标题")
    status: Optional[ConversationStatusEnum] = Field(default=None, description="对话状态")
    category: Optional[str] = Field(default=None, description="对话分类")
    priority: Optional[int] = Field(default=None, ge=1, le=5, description="优先级")


class MessageCreate(BaseModel):
    """创建消息"""
    conversation_id: int = Field(..., description="对话ID")
    content: str = Field(..., description="消息内容")
    role: MessageRoleEnum = Field(..., description="消息角色")
    message_type: MessageTypeEnum = Field(default=MessageTypeEnum.TEXT, description="消息类型")
    
    # 文件信息
    file_url: Optional[str] = Field(default=None, description="文件URL")
    file_name: Optional[str] = Field(default=None, description="文件名")
    file_size: Optional[int] = Field(default=None, description="文件大小")
    
    # 元数据
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="元数据")


class FeedbackRequest(BaseModel):
    """反馈请求"""
    session_id: str = Field(..., description="会话ID")
    rating: int = Field(..., ge=1, le=5, description="评分(1-5)")
    comment: Optional[str] = Field(default=None, max_length=500, description="评论")


class IntentResponse(BaseModel):
    """意图识别响应"""
    intent: str = Field(description="识别的意图")
    confidence: float = Field(ge=0.0, le=1.0, description="置信度")
    method: str = Field(description="识别方法")
    details: Dict[str, Any] = Field(description="详细信息")


class ConversationListResponse(BaseModel):
    """对话列表响应"""
    conversations: List[ConversationResponse] = Field(description="对话列表")
    total: int = Field(description="总数量")
    page: int = Field(description="当前页码")
    size: int = Field(description="每页数量")


class MessageListResponse(BaseModel):
    """消息列表响应"""
    messages: List[MessageResponse] = Field(description="消息列表")
    total: int = Field(description="总数量")
    conversation_id: int = Field(description="对话ID")


class StreamChatChunk(BaseModel):
    """流式聊天块"""
    type: str = Field(description="块类型: content/intent/complete/error")
    content: Optional[str] = Field(default=None, description="内容块")
    intent: Optional[str] = Field(default=None, description="意图")
    intent_label: Optional[str] = Field(default=None, description="意图的中文标签（后端统一管理）")
    confidence: Optional[float] = Field(default=None, description="置信度")
    message_id: Optional[int] = Field(default=None, description="消息ID")
    processing_time: Optional[float] = Field(default=None, description="处理时间")
    session_id: str = Field(description="会话ID")
    error: Optional[str] = Field(default=None, description="错误信息")


class ChatStats(BaseModel):
    """聊天统计"""
    total_conversations: int = Field(description="总对话数")
    active_conversations: int = Field(description="活跃对话数")
    total_messages: int = Field(description="总消息数")
    avg_satisfaction: Optional[float] = Field(default=None, description="平均满意度")
    top_intents: List[Dict[str, Any]] = Field(description="热门意图")
    daily_stats: List[Dict[str, Any]] = Field(description="每日统计")
