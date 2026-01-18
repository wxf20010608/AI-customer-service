"""
AI模型管理器 - 通过API调用方式
支持：阿里云DashScope通义千问（文本和多模态）
"""
import logging
import base64
from typing import Optional, Any, List, Dict, AsyncIterator, Iterator
from langchain_core.language_models.llms import LLM
from langchain_core.callbacks.manager import CallbackManagerForLLMRun
from langchain_core.messages import BaseMessage, AIMessage
import dashscope
from dashscope import Generation, MultiModalConversation

from app.core.config import settings

logger = logging.getLogger(__name__)


class QwenLLM(LLM):
    """通义千问API调用封装"""
    
    api_key: str = ""
    model_name: str = "qwen-turbo"
    temperature: float = 0.7
    max_tokens: int = 2048
    use_fallback: bool = False
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.api_key = settings.MODEL_API_KEY
        self.model_name = settings.MODEL_NAME
        self.temperature = settings.MODEL_TEMPERATURE
        self.max_tokens = settings.MODEL_MAX_LENGTH
        
        # 配置dashscope
        if self.api_key and self.api_key != "your_api_key_here":
            dashscope.api_key = self.api_key
            # 配置dashscope使用HTTP适配器，禁用代理（如果环境变量设置了代理导致连接失败）
            import os
            # 临时设置NO_PROXY以绕过代理（不删除环境变量，避免影响其他功能）
            original_no_proxy = os.environ.get('NO_PROXY', '')
            dashscope_domains = 'dashscope.aliyuncs.com,*.aliyuncs.com'
            if original_no_proxy:
                if dashscope_domains not in original_no_proxy:
                    os.environ['NO_PROXY'] = f"{original_no_proxy},{dashscope_domains}"
                    logger.info(f"已更新NO_PROXY以包含dashscope域名")
            else:
                os.environ['NO_PROXY'] = dashscope_domains
                logger.info("已设置NO_PROXY以绕过代理")
            
            self.use_fallback = False
            logger.info(f"通义千问API已配置，模型：{self.model_name}")
        else:
            logger.warning("API密钥未配置，将使用fallback模式")
            self.use_fallback = True
    
    @property
    def _llm_type(self) -> str:
        """LLM类型"""
        return "qwen"
    
    def _call(
        self,
        prompt: str,
        stop: Optional[list] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> str:
        """调用通义千问API"""
        if self.use_fallback:
            return self._fallback_response(prompt)
        
        try:
            # 确保温度设置合理（0.7-1.0之间，增加响应多样性）
            effective_temperature = kwargs.get('temperature', self.temperature)
            # 限制温度范围，确保响应质量
            if effective_temperature < 0.1:
                effective_temperature = 0.7  # 默认温度
            elif effective_temperature > 1.0:
                effective_temperature = 1.0  # 最大温度
            
            logger.info(f"调用通义千问API: model={self.model_name}, temperature={effective_temperature:.2f}, prompt_length={len(prompt)}")
            
            # 添加重试机制（针对网络连接错误）
            max_retries = 3
            retry_delay = 2  # 秒，增加初始延迟
            response = None
            
            # 需要重试的异常类型
            retryable_exceptions = (
                ConnectionError,
                ConnectionResetError,
                TimeoutError,
                Exception  # 捕获所有异常，但只重试网络相关错误
            )
            
            for attempt in range(max_retries):
                try:
                    response = Generation.call(
                        model=self.model_name,
                        prompt=prompt,
                        temperature=effective_temperature,
                        max_tokens=self.max_tokens,
                        top_p=0.9  # 增加响应多样性
                    )
                    break  # 成功则退出重试循环
                except (ConnectionError, ConnectionResetError, TimeoutError) as retry_error:
                    # 网络连接错误，进行重试
                    if attempt < max_retries - 1:
                        logger.warning(f"网络连接错误（尝试 {attempt + 1}/{max_retries}），{retry_delay}秒后重试: {type(retry_error).__name__}: {retry_error}")
                        import time
                        time.sleep(retry_delay)
                        retry_delay *= 2  # 指数退避
                    else:
                        # 最后一次重试失败，抛出异常
                        logger.error(f"网络连接错误，已重试{max_retries}次: {type(retry_error).__name__}: {retry_error}")
                        raise
                except Exception as retry_error:
                    # 其他类型的错误（如API错误、参数错误等），不重试
                    error_type = type(retry_error).__name__
                    error_msg = str(retry_error)
                    
                    # 检查是否是SSL错误（也属于网络错误，可以重试）
                    if 'SSL' in error_msg or 'SSL' in error_type or 'EOF' in error_msg:
                        if attempt < max_retries - 1:
                            logger.warning(f"SSL/连接错误（尝试 {attempt + 1}/{max_retries}），{retry_delay}秒后重试: {error_type}: {error_msg[:200]}")
                            import time
                            time.sleep(retry_delay)
                            retry_delay *= 2
                            continue
                    
                    # 非网络错误，直接抛出，不重试
                    logger.error(f"API调用失败（非网络错误，不重试）: {error_type}: {error_msg[:200]}")
                    raise
            
            # 检查响应是否成功
            if response and response.status_code == 200:
                logger.info(f"✅ API调用成功，状态码: 200")
                
                # DashScope Generation API的响应格式可能是多种形式，需要兼容处理
                text = None
                
                # DashScope Generation API返回的response.output可能是对象或字典，需要兼容处理
                if hasattr(response, 'output') and response.output:
                    # 方式1：直接从 response.output.text 获取（DashScope标准格式，测试确认可用）
                    try:
                        if hasattr(response.output, 'text'):
                            text = response.output.text
                            # 确保text不为None
                            if text is not None:
                                logger.info(f"✅ 从response.output.text获取到响应，类型: {type(text)}, 长度: {len(str(text)) if text else 0}")
                            else:
                                logger.warning(f"⚠️ response.output.text为None")
                    except Exception as attr_error:
                        logger.error(f"❌ 访问response.output.text失败: {attr_error}", exc_info=True)
                    
                    # 方式2：尝试作为字典访问 response.output['text']（兼容字典类型）
                    if not text:
                        try:
                            if isinstance(response.output, dict) and 'text' in response.output:
                                text = response.output['text']
                                logger.info(f"✅ 从response.output['text']（字典键）获取到响应")
                        except Exception as dict_error:
                            logger.debug(f"字典访问失败: {dict_error}")
                    
                    # 方式3：尝试从 choices[0].message.content 获取（新版格式）
                    if not text:
                        try:
                            choices = None
                            if hasattr(response.output, 'choices'):
                                choices = response.output.choices
                            elif isinstance(response.output, dict) and 'choices' in response.output:
                                choices = response.output['choices']
                            
                            if choices and len(choices) > 0:
                                choice = choices[0]
                                if isinstance(choice, dict):
                                    if 'message' in choice and isinstance(choice['message'], dict):
                                        if 'content' in choice['message']:
                                            text = choice['message']['content']
                                            logger.info(f"✅ 从choices[0].message.content（字典）获取到响应")
                                elif hasattr(choice, 'message'):
                                    if hasattr(choice.message, 'content'):
                                        text = choice.message.content
                                        logger.info(f"✅ 从choices[0].message.content（对象）获取到响应")
                                    elif hasattr(choice.message, 'text'):
                                        text = choice.message.text
                                        logger.info(f"✅ 从choices[0].message.text获取到响应")
                        except Exception as extract_error:
                            logger.debug(f"从choices提取内容失败: {extract_error}")
                    
                    # 方式4：尝试直接访问 response.text（某些版本的格式）
                    if not text and hasattr(response, 'text'):
                        try:
                            text = response.text
                            logger.info(f"✅ 从response.text获取到响应")
                        except Exception as text_error:
                            logger.debug(f"访问response.text失败: {text_error}")
                
                # 处理提取到的文本
                if text:
                    # 如果是列表，需要合并
                    if isinstance(text, list):
                        try:
                            parts = []
                            for item in text:
                                if isinstance(item, dict):
                                    if 'text' in item:
                                        parts.append(str(item['text']))
                                    elif 'content' in item:
                                        parts.append(str(item['content']))
                                    else:
                                        parts.append(str(item))
                                else:
                                    parts.append(str(item))
                            text = "\n".join(parts)
                            logger.info(f"✅ 合并列表响应，共{len(parts)}个部分")
                        except Exception as list_error:
                            logger.warning(f"处理列表响应失败: {list_error}")
                            text = str(text)
                    
                    # 确保是字符串
                    if not isinstance(text, str):
                        text = str(text)
                    
                    # 去除首尾空白
                    text = text.strip()
                    
                    if text:
                        logger.info(f"✅ API返回有效响应，长度: {len(text)} 字符，预览: {text[:100]}...")
                        return text
                    else:
                        logger.warning(f"⚠️ API返回的文本为空（去除空白后）")
                else:
                    logger.warning(f"⚠️ 无法从API响应中提取文本内容")
                    logger.warning(f"   response类型: {type(response)}")
                    if hasattr(response, 'output'):
                        logger.warning(f"   response.output类型: {type(response.output)}")
                        if response.output:
                            logger.warning(f"   response.output属性: {[attr for attr in dir(response.output) if not attr.startswith('_')]}")
                            if hasattr(response.output, 'choices'):
                                logger.warning(f"   choices数量: {len(response.output.choices) if response.output.choices else 0}")
                                if response.output.choices and len(response.output.choices) > 0:
                                    logger.warning(f"   第一个choice类型: {type(response.output.choices[0])}")
                                    logger.warning(f"   第一个choice属性: {[attr for attr in dir(response.output.choices[0]) if not attr.startswith('_')]}")
                
                # 如果所有尝试都失败，才使用fallback
                logger.error(f"❌ 无法从API响应中提取有效内容，使用fallback")
                return self._fallback_response(prompt)
            else:
                status_code = response.status_code if response and hasattr(response, 'status_code') else 'unknown'
                logger.error(f"❌ API调用失败，状态码: {status_code}, 响应类型: {type(response)}")
                if response and hasattr(response, 'message'):
                    logger.error(f"   错误消息: {response.message}")
                if response and hasattr(response, 'code'):
                    logger.error(f"   错误代码: {response.code}")
                if response and hasattr(response, 'request_id'):
                    logger.error(f"   请求ID: {response.request_id}")
                logger.error(f"❌ API调用失败，使用fallback")
                return self._fallback_response(prompt)
                
        except Exception as e:
            logger.error(f"❌ 调用通义千问API出错：{e}", exc_info=True)
            import traceback
            logger.error(f"   详细错误: {traceback.format_exc()}")
            return self._fallback_response(prompt)
    
    async def _acall(
        self,
        prompt: str,
        stop: Optional[list] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> str:
        """异步调用（使用同步方法）"""
        return self._call(prompt, stop, run_manager, **kwargs)
    
    def invoke(self, messages: List[BaseMessage], **kwargs: Any) -> AIMessage:
        """LangChain新版调用接口"""
        try:
            # 将消息列表转换为prompt
            prompt = self._messages_to_prompt(messages)
            response = self._call(prompt, **kwargs)
            return AIMessage(content=response)
        except Exception as e:
            logger.error(f"invoke调用失败: {e}")
            fallback = self._fallback_response(str(messages))
            return AIMessage(content=fallback)
    
    async def ainvoke(self, messages: List[BaseMessage], **kwargs: Any) -> AIMessage:
        """异步invoke"""
        return self.invoke(messages, **kwargs)
    
    def stream(self, messages: List[BaseMessage], **kwargs: Any) -> Iterator[AIMessage]:
        """流式调用"""
        try:
            prompt = self._messages_to_prompt(messages)
            if self.use_fallback:
                # fallback模式：直接返回完整响应
                response = self._fallback_response(prompt)
                # 模拟流式输出，逐字符返回
                for char in response:
                    yield AIMessage(content=char)
                return
            
            # 调用DashScope流式API
            logger.info(f"流式调用通义千问API: model={self.model_name}, prompt_length={len(prompt)}")
            
            # DashScope的stream参数
            response_generator = Generation.call(
                model=self.model_name,
                prompt=prompt,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                top_p=0.9,
                stream=True  # 启用流式
            )
            
            for rsp in response_generator:
                try:
                    # DashScope流式响应可能的格式
                    if hasattr(rsp, 'output') and hasattr(rsp.output, 'text'):
                        text = rsp.output.text
                        if text:
                            logger.debug(f"收到流式chunk: {text[:50]}...")
                            yield AIMessage(content=text)
                    elif hasattr(rsp, 'choices') and rsp.choices:
                        delta = rsp.choices[0].delta
                        if hasattr(delta, 'content') and delta.content:
                            logger.debug(f"收到流式chunk: {delta.content[:50]}...")
                            yield AIMessage(content=delta.content)
                    elif hasattr(rsp, 'content') and rsp.content:
                        logger.debug(f"收到流式chunk: {rsp.content[:50]}...")
                        yield AIMessage(content=rsp.content)
                except Exception as chunk_error:
                    logger.warning(f"处理流式chunk时出错: {chunk_error}")
                    continue
                        
        except Exception as e:
            logger.error(f"流式调用失败: {e}", exc_info=True)
            # 失败时使用fallback
            response = self._fallback_response(str(messages))
            for char in response:
                yield AIMessage(content=char)
    
    async def astream(self, messages: List[BaseMessage], **kwargs: Any) -> AsyncIterator[AIMessage]:
        """异步流式调用"""
        try:
            prompt = self._messages_to_prompt(messages)
            if self.use_fallback:
                response = self._fallback_response(prompt)
                for char in response:
                    yield AIMessage(content=char)
                return
            
            logger.info(f"异步流式调用通义千问API: model={self.model_name}, prompt_length={len(prompt)}")
            
            # DashScope流式API
            response_generator = Generation.call(
                model=self.model_name,
                prompt=prompt,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                top_p=0.9,
                stream=True
            )
            
            for rsp in response_generator:
                try:
                    # DashScope流式响应可能的格式
                    if hasattr(rsp, 'output') and hasattr(rsp.output, 'text'):
                        text = rsp.output.text
                        if text:
                            logger.debug(f"收到流式chunk: {text[:50]}...")
                            yield AIMessage(content=text)
                    elif hasattr(rsp, 'choices') and rsp.choices:
                        delta = rsp.choices[0].delta
                        if hasattr(delta, 'content') and delta.content:
                            logger.debug(f"收到流式chunk: {delta.content[:50]}...")
                            yield AIMessage(content=delta.content)
                    elif hasattr(rsp, 'content') and rsp.content:
                        logger.debug(f"收到流式chunk: {rsp.content[:50]}...")
                        yield AIMessage(content=rsp.content)
                except Exception as chunk_error:
                    logger.warning(f"处理流式chunk时出错: {chunk_error}")
                    continue
                        
        except Exception as e:
            logger.error(f"异步流式调用失败: {e}", exc_info=True)
            response = self._fallback_response(str(messages))
            for char in response:
                yield AIMessage(content=char)
    
    def _messages_to_prompt(self, messages: List[BaseMessage]) -> str:
        """将消息列表转换为prompt"""
        parts = []
        for msg in messages:
            if hasattr(msg, 'content'):
                content = msg.content
                if hasattr(msg, 'role') or hasattr(msg, 'type'):
                    role = getattr(msg, 'role', None) or getattr(msg, 'type', None)
                    if role == 'system':
                        parts.append(f"系统: {content}")
                    elif role == 'human':
                        parts.append(f"用户: {content}")
                    elif role == 'assistant' or role == 'ai':
                        parts.append(f"助手: {content}")
                    else:
                        parts.append(str(content))
                else:
                    parts.append(str(content))
            else:
                parts.append(str(msg))
        
        return "\n".join(parts) if parts else ""
    
    def _fallback_response(self, prompt: str) -> str:
        """回退响应"""
        prompt_lower = prompt.lower()
        
        # 提取用户的实际输入（从prompt中提取"用户当前问题"部分）
        user_input = ""
        if "用户当前问题" in prompt or "=== 用户当前问题" in prompt:
            # 尝试提取用户的实际输入
            import re
            match = re.search(r'用户当前问题.*?===([^=]+)===', prompt, re.DOTALL)
            if match:
                user_input = match.group(1).strip()
            else:
                # 如果找不到，尝试从prompt末尾提取（用户消息通常在最后）
                lines = prompt.split('\n')
                for i in range(len(lines) - 1, max(0, len(lines) - 10), -1):
                    if '用户:' in lines[i] or '用户输入' in lines[i]:
                        user_input = lines[i].split(':', 1)[-1].strip() if ':' in lines[i] else lines[i].strip()
                        break
        
        # 如果提取不到，使用整个prompt
        if not user_input:
            user_input = prompt
        
        user_input_lower = user_input.lower()
        
        if "语音" in user_input_lower or "音频" in user_input_lower:
            return "您好！我收到了您的语音消息。由于我目前无法直接处理语音内容，请您用文字描述一下您的问题，我会尽力为您提供帮助。"
        elif "图片" in user_input_lower or "图像" in user_input_lower:
            return "您好！我收到了您上传的图片。如果您能告诉我图片中的内容或您想问的问题，我会尽力为您提供帮助和分析。您也可以描述图片的主要内容，我会基于您的描述给出专业的建议。"
        elif "文件" in user_input_lower:
            return "您好！我收到了您上传的文件。由于我目前无法直接查看文件内容，请您描述一下文件的内容或您的问题，我会尽力为您提供帮助。"
        # 优化匹配逻辑：更精确地匹配意图，避免误判
        # 按优先级顺序匹配，确保准确识别意图
        
        # 1. 投诉建议相关（优先检查，因为可能包含"问题"、"建议"等通用词）
        if any(word in user_input_lower for word in ['投诉', '投诉建议', '建议', '不满', '意见', 'complaint', '不满意']):
            return "您好！我理解您可能遇到了不愉快的体验。请详细描述您遇到的问题或不满之处，我会认真记录并协助您处理。您的反馈对我们非常重要，我们会尽力解决您的问题。"
        
        # 2. 产品推荐相关（优先检查，因为"产品"和"查询"可能同时出现）
        elif any(word in user_input_lower for word in ['产品推荐', '推荐产品', '商品推荐', '推荐商品', '推荐', '产品介绍']):
            # 根据用户输入生成更有针对性的回复
            if '可购买' in user_input_lower or '能买' in user_input_lower or '买什么' in user_input_lower:
                return "我们店里有丰富的商品供您选择！包括电子产品、家居用品、服装配饰等多个品类。请告诉我您感兴趣的商品类别或具体需求，我会为您推荐最合适的产品。"
            elif '什么商品' in user_input_lower or '有哪些' in user_input_lower:
                return "我们提供多种类型的商品，涵盖电子产品、家居用品、美妆护肤、服装配饰、运动户外等。您想了解哪个类别的商品呢？我可以为您详细介绍。"
            else:
                return "很高兴为您推荐产品！请告诉我您的需求和预算，我会为您推荐最合适的产品。"
        
        # 3. 订单查询相关（需要更精确的匹配，避免仅因为"查询"就匹配）
        elif any(word in user_input_lower for word in ['订单查询', '查询订单', '订单状态', '订单号', '物流', '发货', '配送']):
            return "您好！关于订单查询，请提供您的订单号，我会帮您查询订单状态和物流信息。"
        
        # 4. 产品信息相关（在订单查询之后，避免冲突）
        elif any(word in user_input_lower for word in ['产品', '商品', '购买', 'product']):
            return "很高兴为您推荐产品！请告诉我您的需求和预算，我会为您推荐最合适的产品。"
        
        # 5. 问题解决相关（在投诉之后，避免冲突）
        elif any(word in user_input_lower for word in ['问题', '故障', '帮助', 'help']):
            return "我来帮您解决问题！请详细描述您遇到的问题，我会尽力为您提供解决方案。"
        
        # 6. 问候语
        elif any(word in user_input_lower for word in ['你好', 'hello', 'hi', '您好']):
            return "您好！我是智能客服助手，很高兴为您服务。我可以帮您查询订单、推荐产品、解答问题等。请问有什么可以帮到您的吗？"
        
        # 7. 默认回复
        else:
            return "您好！我是智能客服助手。请问有什么可以帮到您的吗？"


def get_llm() -> QwenLLM:
    """获取LLM实例"""
    return QwenLLM()


class QwenVisionLLM:
    """通义千问多模态模型（支持图像）"""
    
    def __init__(self, model_name: str = "qwen-vl-max"):
        self.api_key = settings.MODEL_API_KEY
        self.model_name = model_name
        
        # 配置dashscope
        if self.api_key and self.api_key != "your_api_key_here":
            dashscope.api_key = self.api_key
            logger.info(f"通义千问多模态模型已配置，模型：{self.model_name}")
        else:
            logger.warning("API密钥未配置，将无法使用多模态模型")
            raise ValueError("API密钥未配置")
    
    def _image_to_base64(self, image_path: str) -> str:
        """将图片转换为base64编码"""
        try:
            from pathlib import Path
            # 处理相对路径和绝对路径
            path = Path(image_path)
            if not path.is_absolute():
                # 如果是相对路径，尝试多个可能的基准目录
                possible_bases = [
                    Path("."),
                    Path("backend"),
                    Path("uploads/images"),
                    Path.cwd(),
                    Path.cwd() / "backend"
                ]
                for base in possible_bases:
                    full_path = base / path
                    if full_path.exists():
                        path = full_path
                        break
                else:
                    # 如果都找不到，尝试直接使用原路径
                    path = Path(image_path)
            
            if not path.exists():
                raise FileNotFoundError(f"图片文件不存在: {image_path} (尝试路径: {path})")
            
            logger.info(f"读取图片文件: {path}")
            with open(path, 'rb') as f:
                image_data = f.read()
                base64_str = base64.b64encode(image_data).decode('utf-8')
                logger.info(f"图片已转换为base64，大小: {len(base64_str)} 字符")
                return base64_str
        except Exception as e:
            logger.error(f"图片转base64失败: {e}，路径: {image_path}")
            raise
    
    def call_with_image(
        self,
        prompt: str,
        image_path: Optional[str] = None,
        image_url: Optional[str] = None,
        **kwargs
    ) -> str:
        """使用多模态模型处理图片和文字"""
        try:
            messages = [
                {
                    "role": "user",
                    "content": []
                }
            ]
            
            # 添加图片和文字到content
            content_list = []
            
            # 添加图片
            if image_path:
                # 读取图片并转换为base64
                image_base64 = self._image_to_base64(image_path)
                
                # 根据文件扩展名确定MIME类型
                from pathlib import Path
                path_obj = Path(image_path)
                ext = path_obj.suffix.lower()
                
                mime_type_map = {
                    '.jpg': 'image/jpeg',
                    '.jpeg': 'image/jpeg',
                    '.png': 'image/png',
                    '.gif': 'image/gif',
                    '.webp': 'image/webp',
                    '.bmp': 'image/bmp'
                }
                mime_type = mime_type_map.get(ext, 'image/jpeg')
                
                # 使用base64编码
                content_list.append({
                    "image": f"data:{mime_type};base64,{image_base64}"
                })
            elif image_url:
                content_list.append({
                    "image": image_url
                })
            
            # 添加文字提示
            if prompt:
                content_list.append({
                    "text": prompt
                })
            
            messages[0]["content"] = content_list
            
            # 调用多模态API
            logger.info(f"调用多模态模型 {self.model_name}，消息数: {len(messages)}")
            response = MultiModalConversation.call(
                model=self.model_name,
                messages=messages
            )
            
            if response.status_code == 200:
                # 提取回复内容
                if response.output and response.output.choices:
                    content = response.output.choices[0].message.content
                    # 兼容列表内容（如 [{"text": "..."}]）
                    if isinstance(content, list):
                        try:
                            parts = []
                            for item in content:
                                if isinstance(item, dict) and 'text' in item:
                                    parts.append(str(item['text']))
                                else:
                                    parts.append(str(item))
                            content = "\n".join(parts)
                        except Exception:
                            content = str(content)
                    else:
                        content = str(content)
                    logger.info(f"多模态模型响应成功，长度: {len(content)}")
                    return content
                logger.warning("模型响应为空")
                return "模型响应为空"
            else:
                error_msg = f"API调用失败，状态码: {response.status_code}"
                if hasattr(response, 'message'):
                    error_msg += f", 错误信息: {response.message}"
                logger.error(error_msg)
                raise Exception(error_msg)
                
        except Exception as e:
            logger.error(f"调用多模态模型出错：{e}")
            raise
    
    def describe_image(self, image_path: str) -> str:
        """生成图片描述"""
        prompt = "请详细描述这张图片的内容，包括图片中的主要对象、场景、颜色、文字等所有可见信息。"
        return self.call_with_image(prompt, image_path=image_path)
    
    def ocr_image(self, image_path: str) -> str:
        """识别图片中的文字（OCR）"""
        prompt = "请识别并提取图片中的所有文字内容，按照从上到下、从左到右的顺序输出。如果图片中没有文字，请回复：未检测到文字。"
        return self.call_with_image(prompt, image_path=image_path)
    
    def analyze_image(self, image_path: str, user_question: str = "") -> str:
        """分析图片并回答用户问题"""
        if user_question:
            prompt = f"用户问：{user_question}\n\n请仔细观察图片，详细回答用户的问题。"
        else:
            prompt = "请仔细观察这张图片，描述图片的主要内容、可能的用途，以及图片中值得注意的细节。"
        return self.call_with_image(prompt, image_path=image_path)


def get_vision_llm(model_name: str = "qwen-vl-max") -> QwenVisionLLM:
    """获取多模态模型实例"""
    return QwenVisionLLM(model_name=model_name)
