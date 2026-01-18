"""
聊天服务
"""
from typing import Dict, Any, Optional, List, AsyncGenerator
import uuid
import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, and_
from datetime import datetime

from app.models.conversation import Conversation, Message, ConversationStatus, MessageRole, MessageType
from app.models.user import User
from app.agents.langgraph_workflow import CustomerServiceWorkflow
from app.core.redis_client import RedisClient
from app.schemas.chat import ChatResponse

logger = structlog.get_logger()


class ChatService:
    """聊天服务类"""
    
    def __init__(self, db: AsyncSession, redis: RedisClient):
        self.db = db
        self.redis = redis
        self.workflow = CustomerServiceWorkflow(db, redis)
    
    async def process_message(
        self,
        session_id: str,
        message: str,
        user_id: Optional[int] = None,
        file_info: Optional[Dict[str, Any]] = None
    ) -> ChatResponse:
        """处理用户消息"""
        try:
            # 获取或创建对话
            conversation = await self._get_or_create_conversation(session_id, user_id)
            
            # 保存用户消息
            user_message = await self._save_message(
                conversation_id=conversation.id,
                content=message,
                role=MessageRole.USER,
                message_type=MessageType.TEXT if not file_info else self._get_message_type(file_info),
                file_info=file_info
            )
            
            # 获取对话上下文
            context = await self._get_conversation_context(conversation)
            
            # 使用工作流处理消息
            start_time = datetime.now()
            result = await self.workflow.process_message(
                user_input=message,
                session_id=session_id,
                user_id=user_id,
                context=context
            )
            processing_time = (datetime.now() - start_time).total_seconds()
            
            # 保存AI响应
            ai_message = await self._save_message(
                conversation_id=conversation.id,
                content=result["response"],
                role=MessageRole.ASSISTANT,
                message_type=MessageType.TEXT,
                intent=result.get("intent"),
                confidence=result.get("confidence"),
                processing_time=processing_time,
                metadata=result.get("metadata")
            )
            
            # 更新对话信息
            await self._update_conversation(
                conversation,
                intent=result.get("intent"),
                context=result.get("context")
            )
            
            # 获取意图标签（后端统一管理）
            from app.core.intent_utils import IntentUtils
            intent_info = IntentUtils.enrich_intent_info(result.get("intent"))
            
            return ChatResponse(
                message_id=ai_message.id,
                user_message_id=user_message.id,
                response=result["response"],
                intent=result.get("intent"),
                intent_label=intent_info["intent_label"],
                confidence=result.get("confidence"),
                session_id=session_id,
                processing_time=processing_time,
                metadata=result.get("metadata", {})
            )
            
        except Exception as e:
            logger.error("消息处理失败", error=str(e), session_id=session_id)
            
            # 获取意图标签（后端统一管理）
            from app.core.intent_utils import IntentUtils
            intent_info = IntentUtils.enrich_intent_info(None)
            
            # 保存错误响应
            error_response = "抱歉，我遇到了一些问题，请稍后再试或联系人工客服。"
            if hasattr(self, 'conversation') and self.conversation:
                await self._save_message(
                    conversation_id=self.conversation.id,
                    content=error_response,
                    role=MessageRole.ASSISTANT,
                    message_type=MessageType.SYSTEM,
                    metadata={"error": str(e)}
                )
            
            return ChatResponse(
                message_id=0,
                response=error_response,
                intent="error",
                intent_label=intent_info["intent_label"],
                confidence=0.0,
                session_id=session_id,
                processing_time=0.0,
                metadata={"error": str(e)}
            )
    
    async def process_message_stream(
        self,
        session_id: str,
        message: str,
        user_id: Optional[int] = None,
        file_info: Optional[Dict[str, Any]] = None
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """流式处理用户消息"""
        try:
            # 获取或创建对话
            conversation = await self._get_or_create_conversation(session_id, user_id)
            
            # 保存用户消息
            user_message = await self._save_message(
                conversation_id=conversation.id,
                content=message,
                role=MessageRole.USER,
                message_type=MessageType.TEXT if not file_info else self._get_message_type(file_info),
                file_info=file_info
            )
            
            # 获取对话上下文
            context = await self._get_conversation_context(conversation)
            
            # 流式处理
            response_content = ""
            start_time = datetime.now()
            
            async for event in self.workflow.stream_process_message(
                user_input=message,
                session_id=session_id,
                user_id=user_id,
                context=context
            ):
                if "response" in event:
                    chunk = event["response"]
                    response_content += chunk
                    
                    yield {
                        "type": "content",
                        "content": chunk,
                        "session_id": session_id
                    }
                elif "intent" in event:
                    # 获取意图标签（后端统一管理）
                    from app.core.intent_utils import IntentUtils
                    intent_info = IntentUtils.enrich_intent_info(event["intent"])
                    
                    yield {
                        "type": "intent",
                        "intent": event["intent"],
                        "intent_label": intent_info["intent_label"],
                        "confidence": event.get("confidence", 0.0),
                        "session_id": session_id
                    }
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            # 保存完整的AI响应
            if response_content:
                ai_message = await self._save_message(
                    conversation_id=conversation.id,
                    content=response_content,
                    role=MessageRole.ASSISTANT,
                    message_type=MessageType.TEXT,
                    processing_time=processing_time
                )
                
                yield {
                    "type": "complete",
                    "message_id": ai_message.id,
                    "processing_time": processing_time,
                    "session_id": session_id
                }
            
        except Exception as e:
            logger.error(f"流式消息处理失败: error={str(e)}, session_id={session_id}")
            yield {
                "type": "error",
                "error": str(e),
                "session_id": session_id
            }
    
    def _get_business_name(self, intent: Optional[str]) -> str:
        """根据意图获取业务名称"""
        intent_map = {
            "order_query": "订单查询",
            "product_recommend": "产品推荐",
            "problem_solve": "技术支持",
            "technical_support": "技术支持",
            "complaint": "投诉建议",
            "pre_sales": "售前问题",
            "presale_question": "售前问题",
            "after_sales": "售后问题",
            "aftersale_question": "售后问题",
            "general_chat": "闲聊",
            "chat": "闲聊",
            "file_upload": "文件上传",
            "file_upload_image": "图片咨询",
            "file_upload_audio": "语音咨询"
        }
        
        if intent and intent in intent_map:
            return intent_map[intent]
        
        # 如果没有匹配的意图，尝试从意图名称中提取关键词
        if intent:
            if "order" in intent.lower() or "订单" in intent:
                return "订单查询"
            elif "product" in intent.lower() or "产品" in intent or "推荐" in intent:
                return "产品推荐"
            elif "problem" in intent.lower() or "问题" in intent or "解决" in intent:
                return "问题解决"
            elif "complaint" in intent.lower() or "投诉" in intent:
                return "投诉建议"
            elif "image" in intent.lower() or "图片" in intent:
                return "图片咨询"
            elif "audio" in intent.lower() or "语音" in intent:
                return "语音咨询"
            elif "售前" in intent or "pre" in intent.lower():
                return "售前问题"
            elif "售后" in intent or "after" in intent.lower():
                return "售后问题"
        
        return "闲聊"
    
    async def _get_user_name(self, user_id: Optional[int]) -> str:
        """获取用户名（优先使用登录时的用户名username）"""
        if not user_id:
            return "访客"
        
        try:
            stmt = select(User).where(User.id == user_id)
            result = await self.db.execute(stmt)
            user = result.scalar_one_or_none()
            if user:
                # 优先使用username（登录时的账号名），如果没有则使用full_name
                return user.username or user.full_name or f"用户{user_id}"
        except Exception as e:
            logger.warning(f"获取用户信息失败: {e}")
        
        return f"用户{user_id}" if user_id else "访客"
    
    def _generate_title(self, username: str, business_name: str) -> str:
        """生成对话标题"""
        return f"{username}：{business_name}"
    
    async def _get_or_create_conversation(
        self,
        session_id: str,
        user_id: Optional[int] = None,
        intent: Optional[str] = None
    ) -> Conversation:
        """获取或创建对话"""
        try:
            # 尝试获取现有对话
            stmt = select(Conversation).where(Conversation.session_id == session_id)
            result = await self.db.execute(stmt)
            conversation = result.scalar_one_or_none()
            
            if conversation:
                return conversation
            
            # 获取用户名和业务名称
            username = await self._get_user_name(user_id)
            business_name = self._get_business_name(intent) if intent else "新对话"
            title = self._generate_title(username, business_name)
            
            # 创建新对话
            conversation = Conversation(
                session_id=session_id,
                user_id=user_id,
                status=ConversationStatus.ACTIVE,
                title=title,
                intent=intent,
                message_count=0
            )
            
            self.db.add(conversation)
            await self.db.commit()
            await self.db.refresh(conversation)
            
            logger.info("创建新对话", session_id=session_id, conversation_id=conversation.id, title=title)
            return conversation
            
        except Exception as e:
            logger.error("获取或创建对话失败", error=str(e))
            await self.db.rollback()
            raise
    
    async def _save_message(
        self,
        conversation_id: int,
        content: str,
        role: MessageRole,
        message_type: MessageType = MessageType.TEXT,
        intent: Optional[str] = None,
        confidence: Optional[float] = None,
        processing_time: Optional[float] = None,
        file_info: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Message:
        """保存消息"""
        try:
            # 确保content不为空
            if not content or not isinstance(content, str):
                content = ""
            content = content.strip() if content else ""
            
            # 如果content为空，根据角色和消息类型提供默认内容
            if not content:
                if role == MessageRole.ASSISTANT:
                    if message_type == MessageType.IMAGE:
                        content = "图片分析完成"
                    elif message_type == MessageType.AUDIO:
                        content = "语音消息已接收"
                    elif message_type == MessageType.FILE:
                        content = "文件已接收"
                    else:
                        content = "您好！我是智能客服助手。请问有什么可以帮助您的吗？"
                elif role == MessageRole.USER:
                    if message_type == MessageType.IMAGE:
                        content = "上传了图片"
                    elif message_type == MessageType.AUDIO:
                        content = "发送了语音消息"
                    elif message_type == MessageType.FILE:
                        content = "上传了文件"
                    else:
                        content = "发送了消息"
            
            message = Message(
                conversation_id=conversation_id,
                content=content,
                role=role,
                message_type=message_type,
                intent=intent,
                confidence=confidence,
                processing_time=processing_time,
                metadata=metadata
            )
            
            # 添加文件信息
            if file_info:
                message.file_name = file_info.get("filename")
                message.file_size = file_info.get("size")
                message.file_url = file_info.get("url")
            
            self.db.add(message)
            
            # 更新对话消息计数和标题（如果是第一条消息或意图变化）
            update_values = {"message_count": Conversation.message_count + 1}
            
            # 如果对话标题还是默认值或是旧格式，或者意图变化了，更新标题
            conversation_obj = await self.db.get(Conversation, conversation_id)
            if conversation_obj:
                # 检查是否需要更新标题
                if intent and conversation_obj.intent != intent:
                    # 意图变化，更新标题
                    username = await self._get_user_name(conversation_obj.user_id)
                    business_name = self._get_business_name(intent)
                    new_title = self._generate_title(username, business_name)
                    update_values["title"] = new_title
                    update_values["intent"] = intent
                elif not conversation_obj.title or conversation_obj.title.startswith("对话 ") or conversation_obj.title.startswith("新对话"):
                    # 标题是默认格式，如果有意图就更新
                    if intent:
                        username = await self._get_user_name(conversation_obj.user_id)
                        business_name = self._get_business_name(intent)
                        new_title = self._generate_title(username, business_name)
                        update_values["title"] = new_title
                        update_values["intent"] = intent
            
            stmt = (
                update(Conversation)
                .where(Conversation.id == conversation_id)
                .values(**update_values)
            )
            await self.db.execute(stmt)
            
            await self.db.commit()
            await self.db.refresh(message)
            
            return message
            
        except Exception as e:
            logger.error("保存消息失败", error=str(e))
            await self.db.rollback()
            raise
    
    async def _get_conversation_context(self, conversation: Conversation) -> Dict[str, Any]:
        """获取对话上下文"""
        try:
            context = {}
            
            # 从Redis获取缓存的上下文
            if self.redis:
                cache_key = f"conversation:{conversation.session_id}"
                cached_context = await self.redis.get(cache_key)
                if cached_context:
                    context.update(cached_context.get("context", {}))
            
            # 获取最近的消息历史
            stmt = (
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(Message.created_at.desc())
                .limit(10)
            )
            result = await self.db.execute(stmt)
            recent_messages = result.scalars().all()
            
            context["recent_messages"] = [
                {
                    "role": msg.role.value,
                    "content": msg.content,
                    "intent": msg.intent,
                    "created_at": msg.created_at.isoformat()
                }
                for msg in reversed(recent_messages)
            ]
            
            # 添加用户信息
            if conversation.user_id:
                stmt = select(User).where(User.id == conversation.user_id)
                result = await self.db.execute(stmt)
                user = result.scalar_one_or_none()
                if user:
                    context["user_info"] = {
                        "id": user.id,
                        "username": user.username,
                        "role": user.role.value
                    }
            
            return context
            
        except Exception as e:
            logger.error("获取对话上下文失败", error=str(e))
            return {}
    
    async def _update_conversation(
        self,
        conversation: Conversation,
        intent: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None
    ):
        """更新对话信息"""
        try:
            update_data = {}
            
            if intent:
                update_data["intent"] = intent
            
            if context:
                update_data["metadata"] = context
            
            if update_data:
                stmt = (
                    update(Conversation)
                    .where(Conversation.id == conversation.id)
                    .values(**update_data)
                )
                await self.db.execute(stmt)
                await self.db.commit()
                
        except Exception as e:
            logger.error("更新对话失败", error=str(e))
    
    def _get_message_type(self, file_info: Dict[str, Any]) -> MessageType:
        """根据文件信息确定消息类型"""
        content_type = file_info.get("content_type", "")
        
        if content_type.startswith("image/"):
            return MessageType.IMAGE
        elif content_type.startswith("audio/"):
            return MessageType.AUDIO
        else:
            return MessageType.FILE
    
    async def list_conversations(
        self,
        user_id: Optional[int] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Conversation]:
        """获取对话列表"""
        try:
            stmt = select(Conversation).where(Conversation.is_deleted == False)  # 排除已删除的对话
            
            # 如果指定了user_id，过滤用户对话
            if user_id:
                stmt = stmt.where(Conversation.user_id == user_id)
            
            # 按更新时间降序排列，最新的在前
            stmt = stmt.order_by(Conversation.updated_at.desc()).offset(offset).limit(limit)
            
            result = await self.db.execute(stmt)
            return result.scalars().all()
        except Exception as e:
            logger.error("获取对话列表失败", error=str(e))
            return []
    
    async def delete_conversation(self, session_id: str) -> bool:
        """删除对话（软删除）"""
        try:
            conversation = await self.get_conversation(session_id)
            if not conversation:
                return False
            
            # 使用软删除
            conversation.soft_delete()
            await self.db.commit()
            
            logger.info(f"对话已删除: session_id={session_id}")
            return True
        except Exception as e:
            await self.db.rollback()
            logger.error(f"删除对话失败: session_id={session_id}, error={str(e)}")
            return False
    
    async def get_conversation(self, session_id: str) -> Optional[Conversation]:
        """获取对话详情"""
        try:
            stmt = select(Conversation).where(
                Conversation.session_id == session_id,
                Conversation.is_deleted == False  # 排除已删除的对话
            )
            result = await self.db.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error("获取对话失败", error=str(e))
            return None
    
    async def get_conversation_messages(
        self,
        session_id: str,
        limit: int = 50,
        offset: int = 0
    ) -> List[Message]:
        """获取对话消息列表"""
        try:
            # 先获取对话
            conversation = await self.get_conversation(session_id)
            if not conversation:
                return []
            
            # 获取消息
            stmt = (
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(Message.created_at.asc())
                .offset(offset)
                .limit(limit)
            )
            result = await self.db.execute(stmt)
            return result.scalars().all()
            
        except Exception as e:
            logger.error("获取对话消息失败", error=str(e))
            return []
    
    async def close_conversation(self, session_id: str) -> bool:
        """关闭对话"""
        try:
            stmt = (
                update(Conversation)
                .where(Conversation.session_id == session_id)
                .values(status=ConversationStatus.CLOSED)
            )
            result = await self.db.execute(stmt)
            await self.db.commit()
            
            return result.rowcount > 0
            
        except Exception as e:
            logger.error("关闭对话失败", error=str(e))
            return False
    
    async def submit_feedback(
        self,
        session_id: str,
        rating: int,
        comment: Optional[str] = None
    ) -> bool:
        """提交对话反馈"""
        try:
            update_data = {"satisfaction_score": float(rating)}
            
            if comment:
                # 将评论添加到元数据中
                conversation = await self.get_conversation(session_id)
                if conversation:
                    metadata = conversation.metadata or {}
                    metadata["feedback_comment"] = comment
                    update_data["metadata"] = metadata
            
            stmt = (
                update(Conversation)
                .where(Conversation.session_id == session_id)
                .values(**update_data)
            )
            result = await self.db.execute(stmt)
            await self.db.commit()
            
            return result.rowcount > 0
            
        except Exception as e:
            logger.error("提交反馈失败", error=str(e))
            return False
