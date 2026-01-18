"""
API路由汇总
"""
from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth_route,
    chat_route,
    upload_route,
    orders_route,
    products_route,
    users_route,
    admin_route,
    knowledge_route,
    mcp_route
)

api_router = APIRouter()

# 认证相关
api_router.include_router(
    auth_route.router,
    prefix="/auth",
    tags=["认证"]
)

# 聊天对话
api_router.include_router(
    chat_route.router,
    prefix="/chat",
    tags=["智能对话"]
)

# 文件上传
api_router.include_router(
    upload_route.router,
    prefix="/upload",
    tags=["文件上传"]
)

# 订单管理
api_router.include_router(
    orders_route.router,
    prefix="/orders",
    tags=["订单管理"]
)

# 产品管理
api_router.include_router(
    products_route.router,
    prefix="/products",
    tags=["产品管理"]
)

# 用户管理
api_router.include_router(
    users_route.router,
    prefix="/users",
    tags=["用户管理"]
)

# 管理功能
api_router.include_router(
    admin_route.router,
    prefix="/admin",
    tags=["管理功能"]
)

# 知识库管理
api_router.include_router(
    knowledge_route.router,
    prefix="/knowledge",
    tags=["知识库"]
)

# MCP (Model Context Protocol) 管理
api_router.include_router(
    mcp_route.router,
    tags=["MCP"]
)
