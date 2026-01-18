"""
基础智能体类
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
import structlog
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langchain_community.chat_message_histories import ChatMessageHistory
from langchain_core.callbacks import BaseCallbackHandler

from app.core.config import settings
from app.core.model_manager import get_llm

logger = structlog.get_logger()


class AgentCallbackHandler(BaseCallbackHandler):
    """智能体回调处理器"""
    
    def __init__(self, agent_name: str):
        self.agent_name = agent_name
        self.start_time = None
        self.tokens_used = 0
    
    def on_llm_start(self, serialized: Dict[str, Any], prompts: List[str], **kwargs):
        """LLM开始时的回调"""
        import time
        self.start_time = time.time()
        logger.info(f"{self.agent_name} LLM开始处理", prompts_count=len(prompts))
    
    def on_llm_end(self, response, **kwargs):
        """LLM结束时的回调"""
        import time
        if self.start_time:
            duration = time.time() - self.start_time
            logger.info(f"{self.agent_name} LLM处理完成", duration=duration)
    
    def on_llm_error(self, error: Exception, **kwargs):
        """LLM错误时的回调"""
        logger.error(f"{self.agent_name} LLM处理错误", error=str(error))


class BaseAgent(ABC):
    """基础智能体抽象类"""
    
    def __init__(self, name: str, model_config: Dict[str, Any] = None):
        self.name = name
        self.model_config = model_config or {}
        self.chat_memory = ChatMessageHistory()
        self.max_history = settings.MAX_CONVERSATION_HISTORY
        self.callback_handler = AgentCallbackHandler(name)
        self.llm = None
        self.tools = []
        self._setup_llm()
        self._setup_tools()
    
    @abstractmethod
    def _setup_llm(self):
        """设置语言模型"""
        pass
    
    @abstractmethod
    def _setup_tools(self):
        """设置工具"""
        pass
    
    @abstractmethod
    async def process(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """处理输入数据"""
        pass
    
    def add_message_to_memory(self, message: BaseMessage):
        """添加消息到记忆"""
        self.chat_memory.add_message(message)
        # 限制历史记录长度
        if len(self.chat_memory.messages) > self.max_history * 2:  # *2 因为包含用户和AI消息
            # 保留最近的消息
            messages = self.chat_memory.messages[-self.max_history * 2:]
            self.chat_memory.clear()
            for msg in messages:
                self.chat_memory.add_message(msg)
    
    def get_conversation_history(self) -> List[BaseMessage]:
        """获取对话历史"""
        return self.chat_memory.messages
    
    def clear_memory(self):
        """清空记忆"""
        self.chat_memory.clear()
    
    def format_system_prompt(self, base_prompt: str, context: Dict[str, Any] = None) -> str:
        """格式化系统提示"""
        if context:
            try:
                return base_prompt.format(**context)
            except KeyError as e:
                logger.warning(f"系统提示格式化失败: {e}")
                return base_prompt
        return base_prompt
    
    def create_messages(
        self, 
        user_input: str, 
        system_prompt: str = None,
        context: Dict[str, Any] = None
    ) -> List[BaseMessage]:
        """创建消息列表"""
        messages = []
        
        # 添加系统消息
        if system_prompt:
            formatted_prompt = self.format_system_prompt(system_prompt, context)
            messages.append(SystemMessage(content=formatted_prompt))
        
        # 添加历史对话
        history = self.get_conversation_history()
        messages.extend(history)
        
        # 添加用户输入
        messages.append(HumanMessage(content=user_input))
        
        return messages
    
    async def invoke_llm(
        self, 
        messages: List[BaseMessage],
        **kwargs
    ) -> str:
        """调用语言模型"""
        try:
            if not self.llm:
                raise ValueError("语言模型未初始化")
            
            # 合并配置
            invoke_config = {**self.model_config, **kwargs}
            
            # 调用模型
            response = await self.llm.ainvoke(
                messages,
                callbacks=[self.callback_handler],
                **invoke_config
            )
            
            # 处理响应：可能是字符串或AIMessage对象
            content = response.content if hasattr(response, 'content') else str(response)
            
            # 添加AI响应到记忆
            self.add_message_to_memory(AIMessage(content=content))
            
            return content
            
        except Exception as e:
            logger.error(f"{self.name} LLM调用失败", error=str(e))
            raise
    
    async def stream_llm(
        self, 
        messages: List[BaseMessage],
        **kwargs
    ):
        """流式调用语言模型"""
        try:
            if not self.llm:
                raise ValueError("语言模型未初始化")
            
            # 合并配置
            invoke_config = {**self.model_config, **kwargs}
            
            # 流式调用
            response_content = ""
            async for chunk in self.llm.astream(
                messages,
                callbacks=[self.callback_handler],
                **invoke_config
            ):
                if hasattr(chunk, 'content') and chunk.content:
                    response_content += chunk.content
                    yield chunk.content
            
            # 添加完整响应到记忆
            if response_content:
                self.add_message_to_memory(AIMessage(content=response_content))
                
        except Exception as e:
            logger.error(f"{self.name} 流式LLM调用失败", error=str(e))
            raise
    
    def get_agent_info(self) -> Dict[str, Any]:
        """获取智能体信息"""
        return {
            "name": self.name,
            "model_config": self.model_config,
            "tools_count": len(self.tools),
            "memory_messages": len(self.get_conversation_history())
        }
    
    def validate_input(self, input_data: Dict[str, Any]) -> bool:
        """验证输入数据"""
        required_fields = self.get_required_fields()
        for field in required_fields:
            if field not in input_data:
                logger.error(f"{self.name} 缺少必需字段: {field}")
                return False
        return True
    
    @abstractmethod
    def get_required_fields(self) -> List[str]:
        """获取必需字段列表"""
        pass
    
    def __repr__(self):
        return f"<{self.__class__.__name__}(name='{self.name}')>"
