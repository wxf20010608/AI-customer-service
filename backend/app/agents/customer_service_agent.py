"""
客服智能体 - 基于LangGraph的多功能客服系统
"""
from typing import Dict, Any, List, Optional, AsyncGenerator
import json
# 使用开源模型替代OpenAI
# from langchain_openai import ChatOpenAI
from app.core.model_manager import get_llm
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.tools import Tool
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict, Annotated
import structlog

from .base_agent import BaseAgent
from .intent_classifier import IntentClassifier
from .order_agent import OrderAgent
from .product_agent import ProductAgent
from app.core.config import AIConfig
from app.services.knowledge_service import KnowledgeService

logger = structlog.get_logger()


class AgentState(TypedDict):
    """智能体状态"""
    messages: Annotated[list, add_messages]
    intent: Optional[str]
    confidence: Optional[float]
    context: Dict[str, Any]
    user_id: Optional[int]
    session_id: str
    next_action: Optional[str]


class CustomerServiceAgent(BaseAgent):
    """客服智能体 - 使用LangGraph编排多个专业智能体"""
    
    def __init__(self, db_session=None, redis_client=None):
        super().__init__("CustomerServiceAgent")
        self.db_session = db_session
        self.redis_client = redis_client
        
        # 初始化子智能体
        self.intent_classifier = IntentClassifier()
        self.order_agent = OrderAgent(db_session)
        self.product_agent = ProductAgent(db_session)
        self.knowledge_service = KnowledgeService(db_session, redis_client)
        
        # 构建工作流图
        self._build_workflow()
    
    def _setup_llm(self):
        """设置语言模型"""
        # 使用开源模型
        self.llm = get_llm()
        # config = AIConfig.get_openai_config()
        # self.llm = ChatOpenAI(
        #     model=config["model"],
        #     temperature=config["temperature"],
        #     max_tokens=config["max_tokens"],
        #     api_key=config["api_key"],
        #     base_url=config["base_url"]
        # )
    
    def _setup_tools(self):
        """设置工具"""
        self.tools = [
            Tool(
                name="search_knowledge",
                description="搜索知识库获取相关信息",
                func=self._search_knowledge
            ),
            Tool(
                name="get_user_context",
                description="获取用户上下文信息",
                func=self._get_user_context
            )
        ]
    
    def _build_workflow(self):
        """构建LangGraph工作流"""
        workflow = StateGraph(AgentState)
        
        # 添加节点
        workflow.add_node("classify_intent", self._classify_intent_node)
        workflow.add_node("handle_order", self._handle_order_node)
        workflow.add_node("handle_product", self._handle_product_node)
        workflow.add_node("handle_general", self._handle_general_node)
        workflow.add_node("generate_response", self._generate_response_node)
        
        # 设置入口点
        workflow.set_entry_point("classify_intent")
        
        # 添加条件边
        workflow.add_conditional_edges(
            "classify_intent",
            self._route_by_intent,
            {
                "order": "handle_order",
                "product": "handle_product", 
                "general": "handle_general"
            }
        )
        
        # 添加边到响应生成
        workflow.add_edge("handle_order", "generate_response")
        workflow.add_edge("handle_product", "generate_response")
        workflow.add_edge("handle_general", "generate_response")
        workflow.add_edge("generate_response", END)
        
        # 编译图
        self.workflow = workflow.compile()
    
    async def _classify_intent_node(self, state: AgentState) -> AgentState:
        """意图分类节点"""
        try:
            last_message = state["messages"][-1]
            user_input = last_message.content if hasattr(last_message, 'content') else str(last_message)
            
            # 使用意图分类器
            result = await self.intent_classifier.classify(user_input)
            
            state["intent"] = result["intent"]
            state["confidence"] = result["confidence"]
            
            logger.info("意图分类完成", intent=result["intent"], confidence=result["confidence"])
            
        except Exception as e:
            logger.error("意图分类失败", error=str(e))
            state["intent"] = "general"
            state["confidence"] = 0.5
        
        return state
    
    async def _handle_order_node(self, state: AgentState) -> AgentState:
        """处理订单相关请求"""
        try:
            last_message = state["messages"][-1]
            user_input = last_message.content if hasattr(last_message, 'content') else str(last_message)
            
            # 使用订单智能体处理
            result = await self.order_agent.process({
                "user_input": user_input,
                "user_id": state.get("user_id"),
                "context": state.get("context", {})
            })
            
            state["context"]["order_result"] = result
            state["next_action"] = "order_handled"
            
        except Exception as e:
            logger.error("订单处理失败", error=str(e))
            state["context"]["error"] = f"订单处理出现问题: {str(e)}"
        
        return state
    
    async def _handle_product_node(self, state: AgentState) -> AgentState:
        """处理产品相关请求"""
        try:
            last_message = state["messages"][-1]
            user_input = last_message.content if hasattr(last_message, 'content') else str(last_message)
            
            # 使用产品智能体处理
            result = await self.product_agent.process({
                "user_input": user_input,
                "user_id": state.get("user_id"),
                "context": state.get("context", {})
            })
            
            state["context"]["product_result"] = result
            state["next_action"] = "product_handled"
            
        except Exception as e:
            logger.error("产品处理失败", error=str(e))
            state["context"]["error"] = f"产品查询出现问题: {str(e)}"
        
        return state
    
    async def _handle_general_node(self, state: AgentState) -> AgentState:
        """处理一般性请求"""
        try:
            last_message = state["messages"][-1]
            user_input = last_message.content if hasattr(last_message, 'content') else str(last_message)
            
            # 搜索知识库
            knowledge_result = await self.knowledge_service.search(user_input)
            
            state["context"]["knowledge_result"] = knowledge_result
            state["next_action"] = "general_handled"
            
        except Exception as e:
            logger.error("一般请求处理失败", error=str(e))
            state["context"]["error"] = f"请求处理出现问题: {str(e)}"
        
        return state
    
    async def _generate_response_node(self, state: AgentState) -> AgentState:
        """生成最终响应"""
        try:
            # 构建系统提示
            system_prompt = self._build_system_prompt(state)
            
            # 准备消息
            messages = [SystemMessage(content=system_prompt)]
            messages.extend(state["messages"])
            
            # 生成响应
            response = await self.invoke_llm(messages)
            
            # 添加响应到状态
            state["messages"].append(AIMessage(content=response))
            
        except Exception as e:
            logger.error("响应生成失败", error=str(e))
            error_response = "抱歉，我现在遇到了一些技术问题，请稍后再试或联系人工客服。"
            state["messages"].append(AIMessage(content=error_response))
        
        return state
    
    def _route_by_intent(self, state: AgentState) -> str:
        """根据意图路由到不同处理节点"""
        intent = state.get("intent", "general")
        
        if intent in ["order_query", "order_status", "order_cancel"]:
            return "order"
        elif intent in ["product_recommend", "product_info", "product_compare"]:
            return "product"
        else:
            return "general"
    
    def _build_system_prompt(self, state: AgentState) -> str:
        """构建系统提示"""
        # 提取知识库结果
        knowledge_result = state.get("context", {}).get("knowledge_result", {})
        faqs = knowledge_result.get("faqs", [])
        kb_items = knowledge_result.get("knowledge_base", [])
        
        # 构建知识库上下文
        context_parts = []
        if faqs or kb_items:
            context_parts.append("=== 知识库检索结果 ===\n")
            
            # 添加FAQ结果
            if faqs:
                context_parts.append("相关FAQ：\n")
                for faq in faqs:
                    context_parts.append(f"Q: {faq.get('question', '')}")
                    context_parts.append(f"A: {faq.get('answer', '')}\n")
            
            # 添加知识库结果
            if kb_items:
                context_parts.append("相关知识：\n")
                for kb in kb_items:
                    content = kb.get('content', '')
                    # 截断过长的内容
                    if len(content) > 200:
                        content = content[:200] + "..."
                    context_parts.append(f"- {kb.get('title', '')}: {content}\n")
            
            context_parts.append("=== 知识库检索结果结束 ===\n")
        
        knowledge_context = "\n".join(context_parts) if context_parts else "无相关知识库内容"
        
        base_prompt = """你是智能客服系统的AI助手，名字叫小智。你的任务是帮助用户解决问题，提供优质的客户服务。

用户意图: {intent}
置信度: {confidence}

{knowledge_context}

请根据以下要求回复用户：
1. **优先使用知识库检索结果**：如果知识库中有相关内容，请直接基于知识库信息回答，不要编造内容
2. **知识库无相关内容时**：可以使用你的知识回答问题，但要明确说明这是基于一般知识
3. 语气友好、专业，用简洁明了的语言回答
4. 如果遇到无法解决的问题，建议用户联系人工客服
"""
        
        return base_prompt.format(
            intent=state.get("intent", "未知"),
            confidence=state.get("confidence", 0),
            knowledge_context=knowledge_context
        )
    
    async def process(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """处理用户输入"""
        try:
            # 验证输入
            if not self.validate_input(input_data):
                raise ValueError("输入数据验证失败")
            
            # 构建初始状态
            initial_state = AgentState(
                messages=[HumanMessage(content=input_data["user_input"])],
                intent=None,
                confidence=None,
                context=input_data.get("context", {}),
                user_id=input_data.get("user_id"),
                session_id=input_data.get("session_id", ""),
                next_action=None
            )
            
            # 运行工作流
            final_state = await self.workflow.ainvoke(initial_state)
            
            # 提取结果
            last_message = final_state["messages"][-1]
            response_content = last_message.content if hasattr(last_message, 'content') else str(last_message)
            
            return {
                "response": response_content,
                "intent": final_state.get("intent"),
                "confidence": final_state.get("confidence"),
                "context": final_state.get("context", {}),
                "processing_info": {
                    "agent": self.name,
                    "workflow_completed": True
                }
            }
            
        except Exception as e:
            logger.error("客服智能体处理失败", error=str(e))
            return {
                "response": "抱歉，我现在遇到了一些问题，请稍后再试或联系人工客服。",
                "intent": "error",
                "confidence": 0,
                "context": {"error": str(e)},
                "processing_info": {
                    "agent": self.name,
                    "workflow_completed": False,
                    "error": str(e)
                }
            }
    
    async def process_stream(self, input_data: Dict[str, Any]) -> AsyncGenerator[Dict[str, Any], None]:
        """流式处理用户输入"""
        try:
            # 先进行意图分类和上下文处理
            initial_state = AgentState(
                messages=[HumanMessage(content=input_data["user_input"])],
                intent=None,
                confidence=None,
                context=input_data.get("context", {}),
                user_id=input_data.get("user_id"),
                session_id=input_data.get("session_id", ""),
                next_action=None
            )
            
            # 运行到响应生成之前的步骤
            state = await self._classify_intent_node(initial_state)
            
            # 根据意图处理
            intent = state.get("intent", "general")
            if intent in ["order_query", "order_status", "order_cancel"]:
                state = await self._handle_order_node(state)
            elif intent in ["product_recommend", "product_info", "product_compare"]:
                state = await self._handle_product_node(state)
            else:
                state = await self._handle_general_node(state)
            
            # 流式生成响应
            system_prompt = self._build_system_prompt(state)
            messages = [SystemMessage(content=system_prompt)]
            messages.extend(state["messages"])
            
            # 发送处理状态
            yield {
                "type": "status",
                "intent": state.get("intent"),
                "confidence": state.get("confidence"),
                "message": "正在生成回复..."
            }
            
            # 流式生成内容
            response_content = ""
            async for chunk in self.stream_llm(messages):
                response_content += chunk
                yield {
                    "type": "content",
                    "content": chunk,
                    "full_content": response_content
                }
            
            # 发送完成状态
            yield {
                "type": "complete",
                "response": response_content,
                "intent": state.get("intent"),
                "confidence": state.get("confidence"),
                "context": state.get("context", {})
            }
            
        except Exception as e:
            logger.error("流式处理失败", error=str(e))
            yield {
                "type": "error",
                "error": str(e),
                "message": "抱歉，处理过程中出现了问题。"
            }
    
    def get_required_fields(self) -> List[str]:
        """获取必需字段"""
        return ["user_input"]
    
    async def _search_knowledge(self, query: str) -> str:
        """搜索知识库"""
        try:
            result = await self.knowledge_service.search(query)
            return json.dumps(result, ensure_ascii=False)
        except Exception as e:
            return f"知识库搜索失败: {str(e)}"
    
    async def _get_user_context(self, user_id: str) -> str:
        """获取用户上下文"""
        try:
            # 这里可以实现获取用户历史、偏好等信息
            return json.dumps({"user_id": user_id, "context": "用户上下文信息"}, ensure_ascii=False)
        except Exception as e:
            return f"获取用户上下文失败: {str(e)}"
