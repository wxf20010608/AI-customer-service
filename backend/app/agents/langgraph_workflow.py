"""
LangGraph工作流编排
"""
from typing import Dict, Any, List, Optional, TypedDict
import structlog
from langgraph.graph import StateGraph, END
# from langgraph.prebuilt import ToolExecutor  # 新版本LangGraph中已移除
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langchain_core.tools import BaseTool

from app.agents.intent_classifier import IntentClassifier
from app.agents.customer_service_agent import CustomerServiceAgent
from app.agents.order_agent import OrderAgent
from app.agents.product_agent import ProductAgent
from app.core.redis_client import RedisClient

logger = structlog.get_logger()


class WorkflowState(TypedDict):
    """工作流状态"""
    messages: List[BaseMessage]
    user_input: str
    intent: Optional[str]
    confidence: Optional[float]
    context: Dict[str, Any]
    response: Optional[str]
    next_action: Optional[str]
    session_id: str
    user_id: Optional[int]
    metadata: Dict[str, Any]


class CustomerServiceWorkflow:
    """客服工作流"""
    
    def __init__(self, db_session, redis_client: RedisClient):
        self.db = db_session
        self.redis = redis_client
        
        # 初始化智能体
        self.intent_classifier = IntentClassifier()
        self.customer_service_agent = CustomerServiceAgent()
        self.order_agent = OrderAgent(db_session)
        self.product_agent = ProductAgent(db_session)
        
        # 构建工作流图
        self.workflow = self._build_workflow()
    
    def _build_workflow(self) -> StateGraph:
        """构建工作流图"""
        workflow = StateGraph(WorkflowState)
        
        # 添加节点
        workflow.add_node("classify_intent", self._classify_intent)
        workflow.add_node("route_to_agent", self._route_to_agent)
        workflow.add_node("customer_service", self._handle_customer_service)
        workflow.add_node("order_query", self._handle_order_query)
        workflow.add_node("product_recommend", self._handle_product_recommend)
        workflow.add_node("general_chat", self._handle_general_chat)
        workflow.add_node("finalize_response", self._finalize_response)
        
        # 设置入口点
        workflow.set_entry_point("classify_intent")
        
        # 添加边
        workflow.add_edge("classify_intent", "route_to_agent")
        
        # 条件路由
        workflow.add_conditional_edges(
            "route_to_agent",
            self._decide_next_step,
            {
                "order_query": "order_query",
                "product_recommend": "product_recommend", 
                "customer_service": "customer_service",
                "general_chat": "general_chat"
            }
        )
        
        # 所有处理节点都指向最终化
        workflow.add_edge("customer_service", "finalize_response")
        workflow.add_edge("order_query", "finalize_response")
        workflow.add_edge("product_recommend", "finalize_response")
        workflow.add_edge("general_chat", "finalize_response")
        
        # 结束
        workflow.add_edge("finalize_response", END)
        
        return workflow.compile()
    
    async def _classify_intent(self, state: WorkflowState) -> WorkflowState:
        """意图分类节点"""
        try:
            logger.info("开始意图分类", user_input=state["user_input"])
            
            result = await self.intent_classifier.classify(state["user_input"])
            
            state["intent"] = result["intent"]
            state["confidence"] = result["confidence"]
            state["metadata"]["intent_classification"] = result
            
            logger.info("意图分类完成", intent=result["intent"], confidence=result["confidence"])
            
            return state
            
        except Exception as e:
            logger.error("意图分类失败", error=str(e))
            state["intent"] = "general_chat"
            state["confidence"] = 0.5
            return state
    
    def _decide_next_step(self, state: WorkflowState) -> str:
        """决定下一步处理"""
        intent = state.get("intent", "general_chat")
        confidence = state.get("confidence", 0.0)
        
        # 低置信度的意图转为通用客服
        if confidence < 0.6:
            return "customer_service"
        
        # 根据意图路由
        intent_routing = {
            "order_query": "order_query",
            "order_status": "order_query", 
            "order_cancel": "order_query",
            "product_recommend": "product_recommend",
            "product_info": "product_recommend",
            "complaint": "customer_service",
            "technical_support": "customer_service",
            "general_chat": "general_chat"
        }
        
        return intent_routing.get(intent, "customer_service")
    
    async def _route_to_agent(self, state: WorkflowState) -> WorkflowState:
        """路由到智能体"""
        # 这里可以添加路由逻辑，比如负载均衡、智能体选择等
        state["next_action"] = self._decide_next_step(state)
        return state
    
    async def _handle_customer_service(self, state: WorkflowState) -> WorkflowState:
        """通用客服处理"""
        try:
            logger.info("通用客服处理开始")
            
            input_data = {
                "user_input": state["user_input"],
                "context": state["context"],
                "intent": state.get("intent"),
                "session_id": state["session_id"]
            }
            
            result = await self.customer_service_agent.process(input_data)
            state["response"] = result["response"]
            state["metadata"]["agent_used"] = "customer_service"
            
            return state
            
        except Exception as e:
            logger.error("通用客服处理失败", error=str(e))
            state["response"] = "抱歉，我遇到了一些问题，请稍后再试或联系人工客服。"
            return state
    
    async def _handle_order_query(self, state: WorkflowState) -> WorkflowState:
        """订单查询处理"""
        try:
            logger.info("订单查询处理开始")
            
            input_data = {
                "user_input": state["user_input"],
                "user_id": state.get("user_id"),
                "context": state["context"],
                "session_id": state["session_id"]
            }
            
            result = await self.order_agent.process(input_data)
            state["response"] = result["response"]
            state["metadata"]["agent_used"] = "order"
            
            # 如果找到了订单信息，添加到上下文
            if "orders" in result:
                state["context"]["recent_orders"] = result["orders"]
            
            return state
            
        except Exception as e:
            logger.error("订单查询处理失败", error=str(e))
            state["response"] = "抱歉，订单查询遇到问题，请提供您的订单号或联系人工客服。"
            return state
    
    async def _handle_product_recommend(self, state: WorkflowState) -> WorkflowState:
        """产品推荐处理"""
        try:
            logger.info("产品推荐处理开始")
            
            input_data = {
                "user_input": state["user_input"],
                "user_id": state.get("user_id"),
                "context": state["context"],
                "session_id": state["session_id"]
            }
            
            result = await self.product_agent.process(input_data)
            state["response"] = result["response"]
            state["metadata"]["agent_used"] = "product"
            
            # 添加推荐产品到上下文
            if "products" in result:
                state["context"]["recommended_products"] = result["products"]
            
            return state
            
        except Exception as e:
            logger.error("产品推荐处理失败", error=str(e))
            state["response"] = "抱歉，产品推荐功能暂时不可用，请稍后再试。"
            return state
    
    async def _handle_general_chat(self, state: WorkflowState) -> WorkflowState:
        """通用聊天处理"""
        try:
            logger.info("通用聊天处理开始")
            
            # 使用客服智能体处理通用聊天
            input_data = {
                "user_input": state["user_input"],
                "context": state["context"],
                "intent": "general_chat",
                "session_id": state["session_id"]
            }
            
            result = await self.customer_service_agent.process(input_data)
            state["response"] = result["response"]
            state["metadata"]["agent_used"] = "general_chat"
            
            return state
            
        except Exception as e:
            logger.error("通用聊天处理失败", error=str(e))
            state["response"] = "很高兴和您聊天！有什么我可以帮助您的吗？"
            return state
    
    async def _finalize_response(self, state: WorkflowState) -> WorkflowState:
        """最终化响应"""
        try:
            # 添加响应元数据
            state["metadata"]["workflow_completed"] = True
            state["metadata"]["final_intent"] = state.get("intent")
            
            # 缓存对话状态
            if self.redis:
                cache_key = f"conversation:{state['session_id']}"
                await self.redis.set(
                    cache_key,
                    {
                        "last_intent": state.get("intent"),
                        "context": state["context"],
                        "metadata": state["metadata"]
                    },
                    expire=3600  # 1小时
                )
            
            logger.info("工作流完成", 
                       intent=state.get("intent"),
                       agent_used=state["metadata"].get("agent_used"))
            
            return state
            
        except Exception as e:
            logger.error("最终化响应失败", error=str(e))
            return state
    
    async def process_message(
        self,
        user_input: str,
        session_id: str,
        user_id: Optional[int] = None,
        context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """处理用户消息"""
        try:
            # 初始化状态
            initial_state = WorkflowState(
                messages=[HumanMessage(content=user_input)],
                user_input=user_input,
                intent=None,
                confidence=None,
                context=context or {},
                response=None,
                next_action=None,
                session_id=session_id,
                user_id=user_id,
                metadata={}
            )
            
            # 执行工作流
            final_state = await self.workflow.ainvoke(initial_state)
            
            return {
                "response": final_state["response"],
                "intent": final_state["intent"],
                "confidence": final_state["confidence"],
                "context": final_state["context"],
                "metadata": final_state["metadata"]
            }
            
        except Exception as e:
            logger.error("工作流处理失败", error=str(e))
            return {
                "response": "抱歉，我遇到了一些问题，请稍后再试。",
                "intent": "error",
                "confidence": 0.0,
                "context": context or {},
                "metadata": {"error": str(e)}
            }
    
    async def stream_process_message(
        self,
        user_input: str,
        session_id: str,
        user_id: Optional[int] = None,
        context: Dict[str, Any] = None
    ):
        """流式处理用户消息"""
        try:
            # 初始化状态
            initial_state = WorkflowState(
                messages=[HumanMessage(content=user_input)],
                user_input=user_input,
                intent=None,
                confidence=None,
                context=context or {},
                response=None,
                next_action=None,
                session_id=session_id,
                user_id=user_id,
                metadata={}
            )
            
            # 流式执行工作流
            async for event in self.workflow.astream(initial_state):
                yield event
                
        except Exception as e:
            logger.error("流式工作流处理失败", error=str(e))
            yield {
                "error": {
                    "response": "抱歉，我遇到了一些问题，请稍后再试。",
                    "intent": "error",
                    "confidence": 0.0,
                    "context": context or {},
                    "metadata": {"error": str(e)}
                }
            }
