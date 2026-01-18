"""
MCP (Model Context Protocol) 管理器
用于统一管理AI模型的上下文、工具调用和资源访问
"""
import logging
from typing import Dict, Any, List, Optional, Callable, AsyncGenerator
from datetime import datetime
from abc import ABC, abstractmethod
from enum import Enum
import json

logger = logging.getLogger(__name__)


class MCPResourceType(str, Enum):
    """MCP资源类型"""
    KNOWLEDGE = "knowledge"  # 知识库
    CONVERSATION = "conversation"  # 对话历史
    PRODUCT = "product"  # 产品信息
    ORDER = "order"  # 订单信息
    USER = "user"  # 用户信息
    FILE = "file"  # 文件资源


class MCPTool:
    """MCP工具定义"""
    
    def __init__(
        self,
        name: str,
        description: str,
        handler: Callable,
        input_schema: Optional[Dict[str, Any]] = None
    ):
        self.name = name
        self.description = description
        self.handler = handler
        self.input_schema = input_schema or {}
    
    async def call(self, **kwargs) -> Any:
        """调用工具"""
        try:
            if asyncio.iscoroutinefunction(self.handler):
                return await self.handler(**kwargs)
            else:
                return self.handler(**kwargs)
        except Exception as e:
            logger.error(f"工具调用失败: {self.name}, 错误: {e}")
            raise


class MCPContext:
    """MCP上下文 - 管理单次对话的完整上下文"""
    
    def __init__(
        self,
        session_id: str,
        user_id: Optional[int] = None,
        intent: Optional[str] = None
    ):
        self.session_id = session_id
        self.user_id = user_id
        self.intent = intent
        self.created_at = datetime.now()
        
        # 上下文数据
        self.messages: List[Dict[str, Any]] = []
        self.resources: Dict[str, Any] = {}
        self.metadata: Dict[str, Any] = {}
        
        # 工具调用记录
        self.tool_calls: List[Dict[str, Any]] = []
        
        # 知识库上下文
        self.knowledge_context: Optional[str] = None
        
    def add_message(self, role: str, content: str, metadata: Optional[Dict] = None):
        """添加消息到上下文"""
        self.messages.append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {}
        })
    
    def add_resource(self, resource_type: str, resource_data: Any):
        """添加资源到上下文"""
        self.resources[resource_type] = resource_data
    
    def get_resource(self, resource_type: str) -> Optional[Any]:
        """获取资源"""
        return self.resources.get(resource_type)
    
    def add_tool_call(self, tool_name: str, args: Dict[str, Any], result: Any):
        """记录工具调用"""
        self.tool_calls.append({
            "tool": tool_name,
            "args": args,
            "result": result,
            "timestamp": datetime.now().isoformat()
        })
    
    def get_formatted_context(self, max_messages: int = 10) -> str:
        """获取格式化的上下文字符串"""
        parts = []
        
        # 添加最近的对话历史
        recent_messages = self.messages[-max_messages:]
        if recent_messages:
            parts.append("=== 对话历史 ===")
            for msg in recent_messages:
                parts.append(f"{msg['role']}: {msg['content']}")
        
        # 添加知识库上下文
        if self.knowledge_context:
            parts.append("\n=== 知识库上下文 ===")
            parts.append(self.knowledge_context)
        
        # 添加资源信息
        if self.resources:
            parts.append("\n=== 可用资源 ===")
            for res_type, res_data in self.resources.items():
                parts.append(f"{res_type}: {str(res_data)[:100]}")
        
        return "\n".join(parts)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "intent": self.intent,
            "created_at": self.created_at.isoformat(),
            "messages_count": len(self.messages),
            "resources": list(self.resources.keys()),
            "tool_calls_count": len(self.tool_calls),
            "metadata": self.metadata
        }


class MCPToolRegistry:
    """MCP工具注册表"""
    
    def __init__(self):
        self.tools: Dict[str, MCPTool] = {}
    
    def register(self, tool: MCPTool):
        """注册工具"""
        self.tools[tool.name] = tool
        logger.info(f"注册MCP工具: {tool.name}")
    
    def get_tool(self, name: str) -> Optional[MCPTool]:
        """获取工具"""
        return self.tools.get(name)
    
    def list_tools(self) -> List[Dict[str, Any]]:
        """列出所有工具"""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_schema
            }
            for tool in self.tools.values()
        ]
    
    async def call_tool(self, name: str, **kwargs) -> Any:
        """调用工具"""
        tool = self.get_tool(name)
        if not tool:
            raise ValueError(f"工具不存在: {name}")
        return await tool.call(**kwargs)


class MCPManager:
    """MCP管理器 - 统一管理上下文和工具"""
    
    def __init__(self):
        self.contexts: Dict[str, MCPContext] = {}
        self.tool_registry = MCPToolRegistry()
        self._setup_default_tools()
    
    def create_context(
        self,
        session_id: str,
        user_id: Optional[int] = None,
        intent: Optional[str] = None
    ) -> MCPContext:
        """创建新的上下文"""
        context = MCPContext(session_id, user_id, intent)
        self.contexts[session_id] = context
        logger.info(f"创建MCP上下文: session_id={session_id}")
        return context
    
    def get_context(self, session_id: str) -> Optional[MCPContext]:
        """获取上下文"""
        return self.contexts.get(session_id)
    
    def remove_context(self, session_id: str):
        """移除上下文"""
        if session_id in self.contexts:
            del self.contexts[session_id]
            logger.info(f"移除MCP上下文: session_id={session_id}")
    
    def _setup_default_tools(self):
        """设置默认工具"""
        # 这里可以注册默认工具
        # 例如：搜索知识库、查询订单、获取产品信息等
        pass
    
    async def enhance_prompt_with_context(
        self,
        context: MCPContext,
        base_prompt: str,
        include_tool_descriptions: bool = True
    ) -> str:
        """使用上下文增强提示词"""
        parts = [base_prompt]
        
        # 添加上下文信息
        formatted_context = context.get_formatted_context()
        if formatted_context:
            parts.append("\n\n=== 上下文信息 ===")
            parts.append(formatted_context)
        
        # 添加可用工具描述
        if include_tool_descriptions and self.tool_registry.tools:
            parts.append("\n\n=== 可用工具 ===")
            for tool_info in self.tool_registry.list_tools():
                parts.append(f"- {tool_info['name']}: {tool_info['description']}")
            parts.append("\n提示：如果需要调用工具，请在回复中明确说明需要调用哪个工具及其参数。")
        
        return "\n".join(parts)
    
    async def process_tool_calls(
        self,
        context: MCPContext,
        tool_requests: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """处理工具调用请求"""
        results = []
        
        for tool_request in tool_requests:
            tool_name = tool_request.get("name")
            tool_args = tool_request.get("args", {})
            
            try:
                result = await self.tool_registry.call_tool(tool_name, **tool_args)
                context.add_tool_call(tool_name, tool_args, result)
                results.append({
                    "tool": tool_name,
                    "success": True,
                    "result": result
                })
            except Exception as e:
                logger.error(f"工具调用失败: {tool_name}, 错误: {e}")
                results.append({
                    "tool": tool_name,
                    "success": False,
                    "error": str(e)
                })
        
        return results
    
    def register_tool(self, tool: MCPTool):
        """注册工具（便捷方法）"""
        self.tool_registry.register(tool)


# 全局MCP管理器实例
_mcp_manager: Optional[MCPManager] = None


def get_mcp_manager() -> MCPManager:
    """获取全局MCP管理器"""
    global _mcp_manager
    if _mcp_manager is None:
        _mcp_manager = MCPManager()
    return _mcp_manager


# 导入asyncio用于检查协程函数
import asyncio

