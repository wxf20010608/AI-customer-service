"""
MCP API端点 - 提供MCP工具和上下文管理接口
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

from app.core.database import get_async_db
from app.core.dependencies import get_current_user, required_auth
from app.services.mcp_service import MCPService
from app.models.user import User

router = APIRouter(prefix="/mcp", tags=["MCP"])


class ToolCallRequest(BaseModel):
    """工具调用请求"""
    tool_name: str
    args: Dict[str, Any] = {}


class ToolCallResponse(BaseModel):
    """工具调用响应"""
    success: bool
    result: Any = None
    error: Optional[str] = None


class ContextResponse(BaseModel):
    """上下文响应"""
    session_id: str
    user_id: Optional[int] = None
    intent: Optional[str] = None
    messages_count: int
    resources: List[str]
    tool_calls_count: int
    metadata: Dict[str, Any] = {}


@router.get("/tools", response_model=List[Dict[str, Any]])
async def list_tools(
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(required_auth)
):
    """获取可用工具列表"""
    try:
        mcp_service = MCPService(db)
        tools = mcp_service.get_available_tools()
        return tools
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取工具列表失败: {str(e)}")


@router.post("/tools/call", response_model=ToolCallResponse)
async def call_tool(
    request: ToolCallRequest,
    session_id: str,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(required_auth)
):
    """调用MCP工具"""
    try:
        mcp_service = MCPService(db)
        result = await mcp_service.process_tool_calls(
            session_id=session_id,
            tool_requests=[{
                "name": request.tool_name,
                "args": request.args
            }]
        )
        
        if result and len(result) > 0:
            tool_result = result[0]
            if tool_result.get("success"):
                return ToolCallResponse(
                    success=True,
                    result=tool_result.get("result")
                )
            else:
                return ToolCallResponse(
                    success=False,
                    error=tool_result.get("error", "工具调用失败")
                )
        else:
            return ToolCallResponse(
                success=False,
                error="工具调用无结果"
            )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"工具调用失败: {str(e)}")


@router.get("/context/{session_id}", response_model=ContextResponse)
async def get_context(
    session_id: str,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(required_auth)
):
    """获取MCP上下文信息"""
    try:
        mcp_service = MCPService(db)
        context = await mcp_service.get_context(session_id)
        
        if not context:
            raise HTTPException(status_code=404, detail="上下文不存在")
        
        context_dict = context.to_dict()
        return ContextResponse(**context_dict)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取上下文失败: {str(e)}")


@router.delete("/context/{session_id}")
async def clear_context(
    session_id: str,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(required_auth)
):
    """清除MCP上下文"""
    try:
        mcp_service = MCPService(db)
        mcp_service.mcp_manager.remove_context(session_id)
        return {"message": "上下文已清除", "session_id": session_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"清除上下文失败: {str(e)}")

