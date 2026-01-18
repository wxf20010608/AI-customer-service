"""
MCP服务 - 集成MCP管理器到聊天服务
"""
import logging
from typing import Dict, Any, Optional, List
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.mcp_manager import (
    get_mcp_manager,
    MCPTool,
    MCPResourceType
)
from app.services.rag_service import RAGService
from app.services.product_service import ProductService

logger = logging.getLogger(__name__)


class MCPService:
    """MCP服务 - 封装MCP管理器，提供业务相关的工具和服务"""
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.mcp_manager = get_mcp_manager()
        self.rag_service = RAGService(db)
        self.product_service = ProductService(db)
        self._setup_tools()
    
    def _setup_tools(self):
        """设置业务相关的MCP工具"""
        
        # 工具1: 搜索知识库
        async def search_knowledge(query: str, category: Optional[str] = None, limit: int = 3) -> Dict[str, Any]:
            """搜索知识库内容"""
            try:
                context = await self.rag_service.get_relevant_context(
                    query=query,
                    intent="general",
                    category=category,
                    max_tokens=1000
                )
                return {
                    "success": True,
                    "context": context,
                    "query": query
                }
            except Exception as e:
                logger.error(f"知识库搜索失败: {e}")
                return {
                    "success": False,
                    "error": str(e)
                }
        
        knowledge_tool = MCPTool(
            name="search_knowledge",
            description="搜索知识库，获取相关的FAQ和知识内容",
            handler=search_knowledge,
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索查询"},
                    "category": {"type": "string", "description": "知识库分类（可选）"},
                    "limit": {"type": "integer", "description": "返回结果数量限制"}
                },
                "required": ["query"]
            }
        )
        self.mcp_manager.register_tool(knowledge_tool)
        
        # 工具2: 查询产品信息
        async def get_product_info(product_id: int) -> Dict[str, Any]:
            """查询产品信息"""
            try:
                product = await self.product_service.get_product(product_id)
                return {
                    "success": True,
                    "product": product
                }
            except Exception as e:
                logger.error(f"产品查询失败: {e}")
                return {
                    "success": False,
                    "error": str(e)
                }
        
        product_tool = MCPTool(
            name="get_product_info",
            description="查询产品详细信息，包括名称、价格、规格等",
            handler=get_product_info,
            input_schema={
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "产品ID"}
                },
                "required": ["product_id"]
            }
        )
        self.mcp_manager.register_tool(product_tool)
        
        # 工具3: 搜索产品
        async def search_products(query: str, category: Optional[str] = None, limit: int = 5) -> Dict[str, Any]:
            """搜索产品"""
            try:
                products = await self.product_service.search_products(
                    query=query,
                    category=category,
                    limit=limit
                )
                return {
                    "success": True,
                    "products": products,
                    "count": len(products)
                }
            except Exception as e:
                logger.error(f"产品搜索失败: {e}")
                return {
                    "success": False,
                    "error": str(e)
                }
        
        search_product_tool = MCPTool(
            name="search_products",
            description="根据关键词搜索产品，支持分类筛选",
            handler=search_products,
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词"},
                    "category": {"type": "string", "description": "产品分类（可选）"},
                    "limit": {"type": "integer", "description": "返回结果数量限制"}
                },
                "required": ["query"]
            }
        )
        self.mcp_manager.register_tool(search_product_tool)
        
        # 工具4: 检查库存
        async def check_stock(product_id: int, quantity: int = 1) -> Dict[str, Any]:
            """检查产品库存"""
            try:
                stock_info = await self.product_service.check_stock(
                    product_id=product_id,
                    quantity=quantity
                )
                return {
                    "success": True,
                    "stock_info": stock_info
                }
            except Exception as e:
                logger.error(f"库存查询失败: {e}")
                return {
                    "success": False,
                    "error": str(e)
                }
        
        stock_tool = MCPTool(
            name="check_stock",
            description="检查产品库存情况",
            handler=check_stock,
            input_schema={
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "产品ID"},
                    "quantity": {"type": "integer", "description": "需要检查的数量"}
                },
                "required": ["product_id"]
            }
        )
        self.mcp_manager.register_tool(stock_tool)
        
        logger.info("MCP工具注册完成")
    
    async def get_context(self, session_id: str) -> Optional[Any]:
        """获取或创建上下文"""
        context = self.mcp_manager.get_context(session_id)
        if not context:
            context = self.mcp_manager.create_context(session_id)
        return context
    
    async def enhance_prompt(
        self,
        session_id: str,
        base_prompt: str,
        include_tools: bool = True
    ) -> str:
        """使用MCP上下文增强提示词"""
        context = await self.get_context(session_id)
        enhanced = await self.mcp_manager.enhance_prompt_with_context(
            context=context,
            base_prompt=base_prompt,
            include_tool_descriptions=include_tools
        )
        return enhanced
    
    async def add_message_to_context(
        self,
        session_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict] = None
    ):
        """添加消息到上下文"""
        context = await self.get_context(session_id)
        context.add_message(role, content, metadata)
    
    async def add_resource_to_context(
        self,
        session_id: str,
        resource_type: str,
        resource_data: Any
    ):
        """添加资源到上下文"""
        context = await self.get_context(session_id)
        context.add_resource(resource_type, resource_data)
    
    async def add_knowledge_context(
        self,
        session_id: str,
        knowledge_context: str
    ):
        """添加知识库上下文"""
        context = await self.get_context(session_id)
        context.knowledge_context = knowledge_context
    
    async def process_tool_calls(
        self,
        session_id: str,
        tool_requests: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """处理工具调用"""
        context = await self.get_context(session_id)
        return await self.mcp_manager.process_tool_calls(context, tool_requests)
    
    def get_available_tools(self) -> List[Dict[str, Any]]:
        """获取可用工具列表"""
        return self.mcp_manager.tool_registry.list_tools()

