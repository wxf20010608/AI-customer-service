"""
基础数据模式
"""
from pydantic import BaseModel, Field
from typing import Any, Dict, Optional
from datetime import datetime


class BaseResponse(BaseModel):
    """基础响应模式"""
    success: bool = Field(default=True, description="请求是否成功")
    message: str = Field(default="操作成功", description="响应消息")
    data: Optional[Any] = Field(default=None, description="响应数据")
    timestamp: datetime = Field(default_factory=datetime.now, description="响应时间")


class PaginationParams(BaseModel):
    """分页参数"""
    page: int = Field(default=1, ge=1, description="页码")
    size: int = Field(default=20, ge=1, le=100, description="每页数量")


class PaginationResponse(BaseModel):
    """分页响应"""
    total: int = Field(description="总数量")
    page: int = Field(description="当前页码")
    size: int = Field(description="每页数量")
    pages: int = Field(description="总页数")
    has_next: bool = Field(description="是否有下一页")
    has_prev: bool = Field(description="是否有上一页")


class TimestampMixin:
    """时间戳混入 - 不继承BaseModel以避免MRO冲突"""
    created_at: datetime = Field(description="创建时间")
    updated_at: datetime = Field(description="更新时间")


class SoftDeleteMixin:
    """软删除混入 - 不继承BaseModel以避免MRO冲突"""
    is_deleted: bool = Field(default=False, description="是否已删除")
    deleted_at: Optional[datetime] = Field(default=None, description="删除时间")
