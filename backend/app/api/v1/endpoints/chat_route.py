"""
智能对话API端点

=================================================================
【核心功能说明 - 修改代码时请务必保留以下功能】
=================================================================

1. **业务意图识别**
   - 自动识别用户问题的业务类型（售前、售后、订单查询等）
   - 基于关键词和对话上下文进行智能判断
   - 保持对话过程中的意图连贯性

2. **业务边界检查**（第187-204行）
   - 检测跨业务问题（如在售后对话中询问售前问题）
   - 自动拒绝回答并友好提示转接到对应业务客服
   - 确保售前/售后等不同业务之间的清晰边界

3. **知识库检索与匹配**（第212-273行）
   - 严格的业务-知识库分类映射（category_mapping）
   - 只有配置了知识库的业务才进行检索（售前、售后）
   - 严格按分类检索，禁止全库搜索
   - 未配置知识库的业务由AI自行生成回答

4. **回答策略**
   - 有知识库：优先使用知识库信息回答
   - 无知识库：AI基于自身知识生成专业回答
   - 跨业务：拒绝回答并提示转接

5. **对话历史管理**
   - 保留最近10条对话记录
   - 基于历史上下文理解当前问题
   - 确保回答的连贯性

=================================================================
【重要提示】
- 修改 category_mapping 时，请确保只有真正有知识库数据的业务才设置分类名
- 业务边界检查逻辑请勿删除，这是确保服务质量的关键
- 提示词构建部分可以优化措辞，但核心逻辑必须保留
=================================================================
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, Body
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional, List
import uuid
import json

from app.core.database import get_async_db
from app.core.redis_client import get_redis
from app.core.dependencies import get_current_user, required_auth
from app.services.chat_service import ChatService
from app.services.multimodal_service import MultimodalService
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    MessageResponse
)
from app.models.conversation import Conversation, Message, MessageRole, MessageType
from app.models.user import User

router = APIRouter()

INTENT_BUSINESS_MAP = {
    "pre_sales": "售前咨询业务",
    "after_sales": "售后支持业务",
    "order_query": "订单查询业务",
    "product_recommend": "产品推荐业务",
    "problem_solve": "问题解决业务",
    "complaint": "投诉建议业务",
    "chat": "一般对话"
}


def _get_intent_based_fallback(intent: str, user_message: str) -> str:
    """根据识别到的意图生成对应的fallback响应"""
    intent_fallbacks = {
        "complaint": "您好！我理解您可能遇到了不愉快的体验。请详细描述您遇到的问题或不满之处，我会认真记录并协助您处理。您的反馈对我们非常重要，我们会尽力解决您的问题。",
        "order_query": "您好！关于订单查询，请提供您的订单号，我会帮您查询订单状态和物流信息。",
        "product_recommend": "很高兴为您推荐产品！请告诉我您的需求和预算，我会为您推荐最合适的产品。",
        "pre_sales": "您好！我是售前咨询客服。请问您想了解哪款产品的信息呢？我可以为您介绍产品特点、功能、价格等详细信息。",
        "after_sales": "您好！我是售后支持客服。请详细描述您遇到的问题，我会尽力协助您解决。",
        "problem_solve": "我来帮您解决问题！请详细描述您遇到的问题，我会尽力为您提供解决方案。",
        "chat": "您好！我是智能客服助手，很高兴为您服务。请问有什么可以帮助您的吗？"
    }
    
    # 如果找到对应的意图fallback，使用它
    if intent in intent_fallbacks:
        return intent_fallbacks[intent]
    
    # 否则，根据用户消息生成通用回复
    if user_message and user_message.strip():
        return f"您好！我是智能客服助手。关于\"{user_message}\"，我很乐意帮助您！请问您需要了解什么具体信息吗？"
    else:
        return "您好！我是智能客服助手。请问有什么可以帮助您的吗？"


@router.post("/send", response_model=ChatResponse)
async def send_message(
    request: ChatRequest,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(required_auth)
):
    """发送文本消息 - 使用RAG增强和MCP上下文管理"""
    import logging
    import time
    from app.core.model_manager import get_llm
    from app.services.rag_service import RAGService
    from app.services.mcp_service import MCPService
    
    logger = logging.getLogger(__name__)
    
    # 初始化MCP服务
    mcp_service = MCPService(db)
    
    # 如果消息为空，提供默认消息（兼容性处理）
    if not request.message or not request.message.strip():
        request.message = "你好"
        logger.info("收到空消息，使用默认消息：你好")
    
    # 识别意图：优先使用请求中显式提供的intent，其次根据内容关键词识别
    detected_intent = request.intent or "chat"
    
    try:
        llm = get_llm()
        rag_service = RAGService(db)
        start_time = time.time()
        
        try:
            # 1. 先获取或创建对话，确保session_id有效
            from app.services.chat_service import ChatService
            from app.core.redis_client import RedisClient
            from app.models.conversation import MessageRole, MessageType
            redis_client = RedisClient()
            chat_service = ChatService(db, redis_client)
            
            # 确保有session_id
            final_session_id = request.session_id or str(uuid.uuid4())
            
            # 获取用户ID（优先使用JWT中的用户，否则使用请求中的user_id）
            actual_user_id = current_user.id
            
            # 2. 先获取对话历史，用于判断上下文意图（在创建对话前获取）
            conversation_history = ""
            history_count = 0
            conversation = None
            context_intent = None  # 从对话上下文推断的意图
            
            try:
                # 尝试获取现有对话
                conversation = await chat_service.get_conversation(final_session_id)
                
                # 获取对话历史（最近的10条消息）
                history_messages = await chat_service.get_conversation_messages(
                    session_id=final_session_id,
                    limit=10,
                    offset=0
                )
                
                if history_messages:
                    # 构建对话历史上下文（只取最近10条）
                    history_list = []
                    for msg in history_messages[-10:]:  # 只取最后10条
                        role = "用户" if msg.role == "user" else "助手"
                        # 保留完整内容，不要截断，让模型看到完整上下文
                        history_list.append(f"{role}: {msg.content}")
                    
                    if history_list:
                        conversation_history = "\n".join(history_list)
                        history_count = len(history_list)
                        logger.info(f"✅ 获取到对话历史，共{history_count}条消息，session_id={final_session_id}")
                    
                    # 从对话历史中推断上下文意图（优先使用最近几条消息的意图）
                    # 检查最近的消息中是否有明确的售后、售前等关键词或意图
                    for msg in reversed(history_messages[-5:]):  # 检查最近5条消息
                        if msg.intent and msg.intent in ["after_sales", "pre_sales", "order_query", "product_recommend"]:
                            context_intent = msg.intent
                            logger.info(f"从对话历史推断上下文意图: {context_intent}")
                            break
                    
                    # 如果没有明确的意图，尝试从消息内容中推断
                    if not context_intent:
                        history_text = conversation_history.lower()
                        if any(word in history_text for word in ['售后', '退换', '退货', '退款', '寄回', '验收']):
                            context_intent = "after_sales"
                            logger.info(f"从对话历史内容推断为售后意图")
                        elif any(word in history_text for word in ['售前', '购买前', '咨询']):
                            context_intent = "pre_sales"
                            logger.info(f"从对话历史内容推断为售前意图")
                        elif any(word in history_text for word in ['订单', '物流', '发货']):
                            context_intent = "order_query"
                            logger.info(f"从对话历史内容推断为订单查询意图")
                        elif any(word in history_text for word in ['推荐', '产品', '商品']):
                            context_intent = "product_recommend"
                            logger.info(f"从对话历史内容推断为产品推荐意图")
                    
                    # 如果有现有对话，也可以从对话的intent字段获取
                    if not context_intent and conversation and conversation.intent:
                        context_intent = conversation.intent
                        logger.info(f"从对话对象获取上下文意图: {context_intent}")
                else:
                    logger.info(f"ℹ️ 无对话历史（可能是首次对话），session_id={final_session_id}")
            except Exception as hist_error:
                logger.error(f"❌ 获取对话历史失败: {hist_error}", exc_info=True)
                conversation_history = ""
            
            # 3. 如果请求中没有明确指定intent，则根据关键词识别，但优先考虑上下文意图
            if not request.intent:
                message_lower = request.message.lower()
                
                # 优先识别售前问题（产品信息、对比、功能、价格等，这些不应该被识别为售后）
                # 售前相关关键词（明确售前问题）
                presale_keywords = ['售前', 'pre-sale', 'pre_sales', 'pre sales', '产品型号', '型号区别', '型号对比', 
                                   '产品区别', '产品对比', '产品功能', '产品配置', '产品规格', '产品参数', 
                                   '有什么区别', '哪个好', '怎么选', '如何选择', '推荐哪个', '买哪个']
                # 售后相关关键词（明确售后问题）
                aftersale_keywords = ['售后', '退换', '退货', '退款', '寄回', '验收', '不符合', '拒绝处理', 
                                    '质量问题', '商品问题', '损坏', '故障', '维修', '换货', 'after-sale', 
                                    'after_sales', 'after sales']
                
                # 如果明确是售前问题，优先识别为售前（不受上下文影响）
                if any(word in message_lower for word in presale_keywords):
                    detected_intent = "pre_sales"
                    logger.info(f"识别为售前问题（基于关键词）")
                # 如果明确是售后问题，识别为售后
                elif any(word in message_lower for word in aftersale_keywords) or context_intent == "after_sales":
                    detected_intent = "after_sales"
                    logger.info(f"识别为售后问题（基于关键词或上下文）")
                # 如果上下文是售前对话，且当前消息包含产品相关信息，优先识别为售前
                elif context_intent == "pre_sales":
                    detected_intent = "pre_sales"
                    logger.info(f"保持售前上下文意图")
                # 产品推荐相关（产品介绍、推荐、价格查询等）
                elif any(word in message_lower for word in ['产品', '推荐', '购买', 'product', '商品', '价格', '多少钱', '有什么']):
                    # 如果是询问产品信息、对比、区别等，应该是售前或产品推荐
                    if any(word in message_lower for word in ['区别', '对比', '型号', '功能', '配置', '规格', '参数']):
                        detected_intent = "pre_sales"
                        logger.info(f"产品信息查询识别为售前")
                    else:
                        detected_intent = "product_recommend"
                # 订单相关
                elif any(word in message_lower for word in ['订单', '查询订单', 'order', '订单号', '物流', '发货']):
                    detected_intent = "order_query"
                # 问题解决相关（一般技术支持）
                elif any(word in message_lower for word in ['问题', '故障', '解决', 'problem', '帮助', '怎么办']):
                    detected_intent = "problem_solve"
                # 投诉建议相关
                elif any(word in message_lower for word in ['投诉', '建议', 'complaint', '意见', '不满意']):
                    detected_intent = "complaint"
                # 如果上下文有明确的意图，且当前消息没有明显的其他意图关键词，保持上下文意图
                elif context_intent and context_intent in ["after_sales", "pre_sales", "order_query", "product_recommend"]:
                    detected_intent = context_intent
                    logger.info(f"保持上下文意图: {detected_intent}")
            
            logger.info(f"收到文本消息: session_id={final_session_id}, message={request.message[:50]}, detected_intent={detected_intent}, context_intent={context_intent}")
            
            # =================================================================
            # 【核心功能 - 智能业务边界检查】
            # =================================================================
            # 功能说明：
            # 1. 检测用户问题是否跨业务（如在售后对话中询问售前问题）
            # 2. 如检测到跨业务，知识库检索范围仍严格限定在当前会话业务
            # 3. 知识库无内容时，引导用户转接到对应业务，保持业务边界
            # =================================================================
            intent_mismatch = False
            potential_cross_business = False  # 标记是否可能是跨业务问题
            cross_business_info = None  # 跨业务信息
            
            raw_detected_intent = detected_intent

            if context_intent == "after_sales" and raw_detected_intent == "pre_sales":
                potential_cross_business = True
                cross_business_info = {
                    "current": "售后支持业务",
                    "detected": "售前咨询业务",
                    "detected_intent": "pre_sales"
                }
                logger.info(f"检测到可能的跨业务：售后对话中询问售前问题，知识库仍将限制在售后业务范围")
            elif context_intent == "pre_sales" and raw_detected_intent == "after_sales":
                potential_cross_business = True
                cross_business_info = {
                    "current": "售前咨询业务",
                    "detected": "售后支持业务",
                    "detected_intent": "after_sales"
                }
                logger.info(f"检测到可能的跨业务：售前对话中询问售后问题，知识库仍将限制在售前业务范围")
            elif conversation and conversation.intent and conversation.intent != raw_detected_intent:
                potential_cross_business = True
                current_business = INTENT_BUSINESS_MAP.get(conversation.intent, "当前业务")
                target_business = INTENT_BUSINESS_MAP.get(detected_intent, "其他业务")
                cross_business_info = {
                    "current": current_business,
                    "detected": target_business,
                    "detected_intent": detected_intent
                }
                logger.info(
                    f"检测到跨业务问题，将触发业务边界处理: session_id={final_session_id}, current_intent={conversation.intent}, detected_intent={detected_intent}"
                )
            
            # 5. 获取或创建对话（传递检测到的intent）
            if not conversation:
                conversation = await chat_service._get_or_create_conversation(
                    final_session_id, 
                    user_id=actual_user_id,
                    intent=detected_intent
                )

            active_intent = conversation.intent if conversation and conversation.intent else raw_detected_intent
            detected_intent = active_intent
            
            # =================================================================
            # 【核心功能 - 请勿删除】知识库检索与业务范围限制
            # =================================================================
            # 功能说明：
            # 1. 只有对应业务有知识库时才检索（售前、售后）
            # 2. 严格按分类检索，禁止全库搜索
            # 3. 如果有知识库，优先使用知识库回答
            # 4. 如果没有知识库，AI自行生成回答
            # 5. 业务边界检查：拒绝跨业务的问题（如售后对话中询问售前问题）
            # =================================================================
            
            kb_context = ""
            kb_category_used = None
            has_knowledge_base = False  # 标识当前业务是否有对应的知识库分类
            
            try:
                # 【重要】根据意图映射到知识库分类（严格一对一映射）
                # 修改此映射时，请确保：
                # 1. 只有真正有知识库数据的业务才设置分类名称
                # 2. 没有知识库的业务设置为 None，AI将自行生成回答
                # 3. 分类名称必须与知识库中的实际分类名称完全一致
                category_mapping = {
                    "pre_sales": "售前问题",      # 有知识库：产品信息、产品对比等
                    "after_sales": "售后问题",    # 有知识库：退换货、退款等
                    "product_recommend": None,    # 无知识库：AI自行推荐
                    "order_query": None,          # 无知识库：需要对接订单系统
                    "problem_solve": None,        # 无知识库：AI自行解决
                    "complaint": None,            # 无知识库：AI自行处理
                    "chat": None                  # 无知识库：闲聊
                }

                # 确定知识库检索所使用的业务意图：
                # - 如果对话已经锁定意图，则始终按照会话意图检索
                # - 否则（新对话）按照本次识别的意图检索
                kb_lookup_intent = conversation.intent if (conversation and conversation.intent) else detected_intent
                kb_category = category_mapping.get(kb_lookup_intent)
                
                if kb_category:
                    # 有特定分类，只搜索该分类，禁止全库/跨业务搜索
                    has_knowledge_base = True
                    kb_context = await rag_service.get_relevant_context(
                        request.message, 
                        intent=kb_lookup_intent,
                        category=kb_category
                    )
                    kb_category_used = kb_category
                    logger.info(
                        f"按业务意图 '{kb_lookup_intent}' (分类: '{kb_category}') 搜索知识库，结果长度: {len(kb_context) if kb_context else 0}"
                    )
                else:
                    has_knowledge_base = False
                    kb_context = ""
                    logger.info(
                        f"业务 '{kb_lookup_intent}' 没有对应的知识库分类，跳过知识库检索"
                    )

                if potential_cross_business and kb_lookup_intent != detected_intent:
                    target_business_name = (
                        cross_business_info['detected'] if cross_business_info else detected_intent
                    )
                    logger.info(
                        f"跨业务场景：保留会话业务 '{kb_lookup_intent}' 的知识库检索，禁止访问 '{target_business_name}' 知识库"
                    )
                
                if kb_context:
                    logger.info(f"✅ 获取到知识库上下文，长度: {len(kb_context)}, 分类: {kb_category_used}")
                else:
                    if has_knowledge_base:
                        logger.info(f"ℹ️ 未在'{kb_category_used}'分类中检索到相关知识库内容")
                    else:
                        logger.info(f"ℹ️ 业务'{detected_intent}'没有对应的知识库分类")
            except Exception as kb_error:
                logger.warning(f"获取知识库上下文失败: {kb_error}")
                kb_context = ""
                has_knowledge_base = False
            
            if conversation and conversation.intent and conversation.intent != raw_detected_intent:
                intent_mismatch = True
                current_business = INTENT_BUSINESS_MAP.get(conversation.intent, "当前业务")
                target_business = INTENT_BUSINESS_MAP.get(raw_detected_intent, "其他业务")
                boundary_response = (
                    f"当前对话属于{current_business}。为了确保服务准确性，如需咨询{target_business}，"
                    "请点击“开始新对话”或联系对应业务的客服，我们会立即为您转接。"
                )
                logger.info(
                    "业务边界拦截跨业务请求",
                    session_id=final_session_id,
                    conversation_intent=conversation.intent,
                    detected_intent=raw_detected_intent
                )
                
                try:
                    user_msg = await chat_service._save_message(
                        conversation_id=conversation.id,
                        content=request.message,
                        role=MessageRole.USER,
                        message_type=MessageType.TEXT
                    )
                except Exception as save_user_error:
                    logger.warning(f"保存跨业务用户消息失败: {save_user_error}")
                    user_msg = None
                
                processing_time = time.time() - start_time
                
                try:
                    ai_msg = await chat_service._save_message(
                        conversation_id=conversation.id,
                        content=boundary_response,
                        role=MessageRole.ASSISTANT,
                        message_type=MessageType.TEXT,
                        intent=conversation.intent,
                        confidence=0.0,
                        processing_time=processing_time,
                        metadata={
                            "boundary_blocked": True,
                            "requested_intent": raw_detected_intent
                        }
                    )
                    message_id = ai_msg.id
                except Exception as save_ai_error:
                    logger.warning(f"保存跨业务拦截消息失败: {save_ai_error}")
                    message_id = 0
                
                try:
                    await mcp_service.add_message_to_context(
                        final_session_id,
                        role="user",
                        content=request.message,
                        metadata={"intent": conversation.intent, "boundary_blocked": True}
                    )
                    await mcp_service.add_message_to_context(
                        final_session_id,
                        role="assistant",
                        content=boundary_response,
                        metadata={
                            "intent": conversation.intent,
                            "boundary_blocked": True,
                            "requested_intent": raw_detected_intent
                        }
                    )
                except Exception as mcp_error:
                    logger.warning(f"MCP记录跨业务拦截信息失败: {mcp_error}")
                
                from app.core.intent_utils import IntentUtils
                intent_info = IntentUtils.enrich_intent_info(conversation.intent)
                
                return ChatResponse(
                    message_id=message_id,
                    user_message_id=user_msg.id if user_msg else None,
                    response=boundary_response,
                    intent=conversation.intent,
                    intent_label=intent_info["intent_label"],
                    confidence=0.0,
                    session_id=final_session_id,
                    processing_time=processing_time,
                    metadata={
                        "boundary_blocked": True,
                        "requested_intent": raw_detected_intent
                    }
                )
            
            # 6. 构建增强的提示词（确保每次都有唯一性）
            from datetime import datetime
            current_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            # 添加业务范围限制（根据意图）
            business_type = INTENT_BUSINESS_MAP.get(detected_intent, "当前业务")
            
            # 开始构建提示词 - 首先强调业务范围限制
            prompt_parts = []
            prompt_parts.append("你是智能客服系统的AI助手。")
            prompt_parts.append(f"\n{'='*80}")
            prompt_parts.append(f"🚨 【强制约束 - 必须严格遵守，违反将导致回答错误】")
            prompt_parts.append(f"{'='*80}")
            prompt_parts.append(f"**当前业务范围：{business_type}**")
            prompt_parts.append(f"**业务范围限制：你只能回答与{business_type}相关的问题，严禁回答任何无关话题。**")
            prompt_parts.append(f"**违反后果：如果回答与业务范围不符，将被视为严重错误。**")
            
            # 说明当前业务是否有对应的知识库
            if has_knowledge_base and kb_category_used:
                prompt_parts.append(f"**知识库**：当前业务有对应的知识库分类（'{kb_category_used}'），已从该分类中检索相关内容。")
            else:
                prompt_parts.append(f"**知识库**：当前业务没有对应的知识库分类，将使用你的知识来回答问题。")
            
            # 定义各业务的范围和边界（更详细的定义）
            business_scopes = {
                "pre_sales": {
                    "name": "售前咨询业务",
                    "allowed": "产品信息、产品对比、产品型号区别、产品功能、产品配置、产品规格、价格咨询、购买建议、如何选择产品、产品参数等购买前的咨询",
                    "forbidden": "退换货、退款、售后问题、订单查询、物流信息、天气、新闻、娱乐、编程、历史、地理等与售前咨询无关的任何话题"
                },
                "after_sales": {
                    "name": "售后支持业务",
                    "allowed": "退换货流程、退款申请、商品质量问题、维修服务、验收标准、拒绝处理、已购买商品的使用问题、保修咨询等售后相关问题",
                    "forbidden": "产品对比、产品型号选择、价格咨询、购买建议、天气、新闻、娱乐、编程、历史、地理等与售后支持无关的任何话题"
                },
                "order_query": {
                    "name": "订单查询业务",
                    "allowed": "订单状态查询、物流信息查询、发货情况、订单详情、配送时间等订单相关问题",
                    "forbidden": "产品咨询、退换货、价格、天气、新闻、娱乐、编程、历史、地理等与订单查询无关的任何话题"
                },
                "product_recommend": {
                    "name": "产品推荐业务",
                    "allowed": "产品推荐、产品介绍、适合的产品选择、产品特点说明等",
                    "forbidden": "退换货、订单查询、物流、天气、新闻、娱乐、编程、历史、地理等与产品推荐无关的任何话题"
                },
                "problem_solve": {
                    "name": "问题解决业务",
                    "allowed": "技术支持、使用问题、故障排除、操作指导、使用教程等",
                    "forbidden": "产品价格、订单查询、退换货、天气、新闻、娱乐、历史、地理等与问题解决无关的任何话题"
                },
                "complaint": {
                    "name": "投诉建议业务",
                    "allowed": "投诉、建议、意见反馈、服务不满等",
                    "forbidden": "产品咨询、订单查询、天气、新闻、娱乐、编程、历史、地理等与投诉建议无关的任何话题"
                },
                "chat": {
                    "name": "一般对话",
                    "allowed": "问候、感谢、简短闲聊（限于客服场景下的礼貌用语）",
                    "forbidden": "深入闲聊、天气、新闻、娱乐、编程、历史、地理等与客服业务完全无关的话题"
            }
            }
            
            current_scope_info = business_scopes.get(detected_intent, {
                "name": business_type,
                "allowed": "请根据业务名称理解范围",
                "forbidden": "与当前业务无关的任何话题"
            })
            
            prompt_parts.append(f"\n**业务范围详细定义**：")
            prompt_parts.append(f"- **业务名称**：{current_scope_info['name']}")
            prompt_parts.append(f"- **允许回答的话题**：{current_scope_info['allowed']}")
            prompt_parts.append(f"- **严禁回答的话题**：{current_scope_info['forbidden']}")
            
            # 如果有对话历史，说明这是持续对话，应该保持业务范围的连贯性
            if conversation_history:
                prompt_parts.append(f"\n**重要说明**：这是一个持续进行的对话（已有{history_count}条历史消息）。")
            # 智能处理跨业务问题的策略
            if potential_cross_business and cross_business_info:
                prompt_parts.append(f"\n**⚠️ 智能跨业务处理策略**：")
                prompt_parts.append(f"检测到用户问题可能属于{cross_business_info['detected']}，但当前会话是{cross_business_info['current']}。")
                prompt_parts.append(f"\n**处理策略（严格遵守业务边界）**：")
                prompt_parts.append(f"1. **禁止跨业务知识检索**：只能基于当前会话所属业务（{cross_business_info['current']}）的知识库或现有记录回答，严禁引用或假设{cross_business_info['detected']}业务的知识库内容。")
                prompt_parts.append(f"2. **友好提醒与引导**：当用户持续咨询{cross_business_info['detected']}相关问题时，礼貌说明业务边界，并建议转接到专门的{cross_business_info['detected']}客服。")
                prompt_parts.append(f"3. **通用信息的使用**：在不违反业务边界的前提下，可提供一些通用流程提示或注意事项，但不得给出针对{cross_business_info['detected']}的详细方案或政策。")
                prompt_parts.append(f"4. **完全无关的话题（如天气、新闻、娱乐等）**：必须拒绝：\"抱歉，我是专门处理{business_type}的客服助手，您询问的话题不在我的服务范围内。\"")
            else:
                prompt_parts.append(f"\n**⚠️ 无关话题拒绝策略（必须执行）**：")
                prompt_parts.append(f"在回答之前，你必须先判断用户的问题是否属于{business_type}范围：")
                prompt_parts.append(f"\n**1. 完全无关的话题（如天气、新闻、娱乐、编程等）**")
                prompt_parts.append(f"   - 必须立即拒绝，使用以下模板：")
                prompt_parts.append(f"   - \"抱歉，我是专门处理{business_type}的客服助手，您询问的话题不在我的服务范围内。如果您有关于{current_scope_info['allowed']}方面的问题，我很乐意帮助您！\"")
                prompt_parts.append(f"\n**2. 符合当前业务的问题**")
                prompt_parts.append(f"   - 直接提供专业、详细的回答")
                prompt_parts.append(f"   - 如果有知识库信息，优先使用知识库内容")
                prompt_parts.append(f"   - 不要在回答中说明判断过程")
            
            
            if potential_cross_business:
                prompt_parts.append(f"\n**智能回答示例**：")
                prompt_parts.append(f"- 如果当前业务知识库提供了可用信息：在确保内容属于{cross_business_info['current']}业务的前提下直接回答。")
                prompt_parts.append(f"- 如果当前业务知识库没有相关内容：\"您询问的是{cross_business_info['detected']}相关的问题。当前我是{cross_business_info['current']}客服，无法直接处理，但可以先提供一些基础提醒：[回应]。如需详细支持，建议转接到专门的{cross_business_info['detected']}客服。\"")
            else:
                prompt_parts.append(f"\n**拒绝话术示例（照此执行）**：")
                prompt_parts.append(f"- 无关话题：\"抱歉，我是{business_type}的专属客服，您的问题不在我的服务范围。如果您有{business_type}相关的问题，我很乐意帮您！\"")
                prompt_parts.append(f"- 禁止说：\"根据我的业务范围...\"、\"经过判断...\"等内部处理过程，直接拒绝即可")
                
            if conversation_history:
                prompt_parts.append(f"\n**上下文连贯性**：")
                prompt_parts.append(f"- 如果对话历史显示用户之前询问的是{current_scope_info['name']}相关问题，那么当前消息的相关问题也应该视为同一业务的延续")
                if potential_cross_business:
                    prompt_parts.append(f"- 业务边界：虽然检测到跨业务问题，但如果知识库有相关内容，可以智能回答")
                else:
                    prompt_parts.append(f"- 业务边界：售前和售后有明确边界，但可以智能处理")
            
            prompt_parts.append(f"\n{'='*80}")
            prompt_parts.append(f"🚨 以上业务范围约束是强制性的，必须严格执行，不得违反")
            prompt_parts.append(f"{'='*80}")
            
            # 添加对话历史（如果有）
            if conversation_history:
                prompt_parts.append(f"\n=== 对话历史记录（共{history_count}条） ===\n{conversation_history}\n=== 历史记录结束 ===\n")
                prompt_parts.append("重要提示：请仔细阅读上述对话历史，理解用户之前的问题和上下文，确保你的回答与历史对话连贯一致。")
            
            # 添加知识库上下文（如果有）
            if kb_context:
                prompt_parts.append(f"\n{'='*60}")
                prompt_parts.append("=== 相关知识库信息 ===")
                prompt_parts.append(f"{'='*60}")
                prompt_parts.append(f"{kb_context}")
                prompt_parts.append(f"{'='*60}")
                prompt_parts.append("=== 知识库信息结束 ===")
                prompt_parts.append(f"{'='*60}\n")
                prompt_parts.append("**⚠️ 极其重要**：")
                prompt_parts.append("1. 你必须严格基于上述知识库信息来回答用户问题")
                prompt_parts.append("2. 禁止编造、禁止添加知识库中没有的内容")
                prompt_parts.append("3. 如果知识库内容与用户问题匹配，直接使用知识库内容")
                prompt_parts.append("4. 如果知识库信息不完整，只能说明部分情况，不要补充额外内容")
                prompt_parts.append("5. **不要说明你使用了知识库信息，直接回答问题，不要出现\"根据知识库信息\"、\"您可以这样处理\"等解释性语句**")
            else:
                prompt_parts.append("\n**重要提示**：当前没有检索到相关知识库内容，请使用你的知识来回答问题，但必须确保回答与当前业务相关。")
            
            # 添加当前用户问题（确保清晰标识）
            prompt_parts.append(f"\n{'='*60}")
            prompt_parts.append(f"=== 用户当前问题（时间：{current_time_str}） ===")
            prompt_parts.append(f"{'='*60}")
            prompt_parts.append(f"{request.message}")
            prompt_parts.append(f"{'='*60}")
            prompt_parts.append("=== 当前问题结束 ===")
            prompt_parts.append(f"{'='*60}\n")
            
            # 添加回复要求 - 使用更强烈的格式
            prompt_parts.append(f"\n{'='*80}")
            prompt_parts.append("🚨 【回答要求 - 必须严格遵守】")
            prompt_parts.append(f"{'='*80}")
            prompt_parts.append(f"\n**第一步：智能业务范围检查（内部判断，绝对不要显示在回答中）**")
            if potential_cross_business and cross_business_info:
                prompt_parts.append(f"检测到用户问题可能属于{cross_business_info['detected']}，但当前会话是{cross_business_info['current']}。")
                prompt_parts.append(f"\n**智能处理策略：**")
                prompt_parts.append(f"1. **保持业务边界**：只能使用{cross_business_info['current']}业务的知识库或已有信息，禁止访问或引用{cross_business_info['detected']}业务的知识库。")
                prompt_parts.append(f"2. **知识库可用时**：若已提供的知识库上下文属于当前业务且足以作答，可直接回答；若信息不足，说明业务限制并建议转接到{cross_business_info['detected']}客服。")
                prompt_parts.append(f"3. **完全无关的话题（如天气、新闻、娱乐等）**：")
                prompt_parts.append(f"   - 必须拒绝：\"抱歉，我是专门处理{business_type}的客服助手，您询问的话题不在我的服务范围内。\"")
            else:
                prompt_parts.append(f"在回答之前，你必须先判断：用户的问题是否属于当前业务范围（{business_type}）？")
                prompt_parts.append(f"\n**如果不属于当前业务范围（完全无关的话题）**：")
                prompt_parts.append(f"   - 立即拒绝：\"抱歉，我是专门处理{business_type}的客服助手，您询问的话题不在我的服务范围内。\"")
                prompt_parts.append(f"\n**如果属于当前业务范围：**")
                prompt_parts.append(f"   - 直接回答问题，绝对不要说明\"用户的问题属于当前业务范围\"等判断过程")
            prompt_parts.append(f"\n**第二步：回答格式要求（绝对禁止的行为）**")
            prompt_parts.append(f"以下行为是严格禁止的，违反将被视为错误回答：")
            prompt_parts.append(f"   ❌ 禁止：\"步骤1：业务范围检查...\"、\"经过判断...\"等内部处理过程")
            prompt_parts.append(f"   ❌ 禁止：\"用户的问题属于当前业务范围（售后支持业务）\"等说明性语句")
            prompt_parts.append(f"   ❌ 禁止：\"根据对话历史...\"、\"根据知识库信息...\"等解释性语句")
            prompt_parts.append(f"   ❌ 禁止：\"您可以这样处理：\"、\"建议您：\"等引导性语句")
            prompt_parts.append(f"   ❌ 禁止：在回答中重复用户的问题（如\"下单后多久能收到货？答案是...\"）")
            prompt_parts.append(f"   ❌ 禁止：\"关于您问的...\"、\"针对您的问题...\"等重复问题的语句")
            prompt_parts.append(f"\n**正确的回答方式：**")
            prompt_parts.append(f"   ✅ 直接给出答案，就像人工客服一样自然简洁")
            prompt_parts.append(f"   ✅ 不要重复问题本身，假设用户已经知道你在回答什么问题")
            prompt_parts.append(f"   ✅ 使用友好专业的语气，直接提供信息")
            
            if kb_context:
                prompt_parts.append(f"\n**第三步：知识库使用要求（有知识库时）**")
                prompt_parts.append(f"1. **严格基于知识库**：必须严格基于上述知识库信息（分类：{kb_category_used}）回答")
                prompt_parts.append(f"2. **禁止编造**：绝对不要添加知识库中没有的内容，不要补充额外信息")
                prompt_parts.append(f"3. **直接使用**：如果知识库有相关内容，直接使用知识库内容回答，不要说明来源")
                prompt_parts.append(f"4. **信息不完整时**：如果知识库信息不完整，只能说明部分情况，不要补充额外内容")
                prompt_parts.append(f"5. **对话连贯性**：如果提供了对话历史，请基于历史上下文来理解当前问题，确保回答连贯一致")
                prompt_parts.append(f"6. **回答质量**：用友好专业的语气，针对性地回答用户的问题，不要重复之前已经回答过的内容")
                prompt_parts.append(f"\n**🚨 最重要规则（违反将导致回答错误）**：")
                prompt_parts.append(f"   - 直接回答问题，绝对不要提及\"根据知识库信息\"、\"根据对话历史\"等内部处理过程")
                prompt_parts.append(f"   - 绝对不要在回答中重复或引用用户的问题（例如：\"关于您问的下单后多久能收到货，答案是...\"）")
                prompt_parts.append(f"   - 直接给出答案即可，就像用户已经知道你在回答什么问题一样")
                prompt_parts.append(f"   - 不要使用\"您可以这样处理：\"、\"建议您：\"等引导性语句")
            else:
                prompt_parts.append(f"\n**第三步：回答要求（无知识库时）**")
                if has_knowledge_base:
                    prompt_parts.append(f"⚠️ 当前业务有知识库分类（'{kb_category_used}'），但未检索到相关内容。请使用你的知识回答问题，但要确保与当前业务相关。")
                else:
                    prompt_parts.append(f"当前业务没有对应的知识库分类，请使用你的知识回答问题，但要确保与当前业务相关。")
                prompt_parts.append(f"1. **对话连贯性**：如果提供了对话历史，请基于历史上下文来理解当前问题，确保回答连贯一致")
                prompt_parts.append(f"2. **回答质量**：用友好专业的语气，针对性地回答用户的问题，不要重复之前已经回答过的内容")
                prompt_parts.append(f"\n**🚨 最重要规则（违反将导致回答错误）**：")
                prompt_parts.append(f"   - 直接回答问题，绝对不要提及\"业务范围判断\"、\"知识库检索\"等内部处理过程")
                prompt_parts.append(f"   - 绝对不要在回答中重复或引用用户的问题（例如：\"关于您问的下单后多久能收到货，答案是...\"）")
                prompt_parts.append(f"   - 直接给出答案即可，就像用户已经知道你在回答什么问题一样")
                prompt_parts.append(f"   - 不要使用\"您可以这样处理：\"、\"建议您：\"等引导性语句")
            
            # 添加最终总结性指令（强调必须遵守）
            prompt_parts.append(f"\n{'='*80}")
            prompt_parts.append("🚨 【最终指令 - 开始回答前必须阅读】")
            prompt_parts.append(f"{'='*80}")
            prompt_parts.append("在开始回答之前，请再次确认：")
            if potential_cross_business and cross_business_info:
                prompt_parts.append(f"1. ✅ 检测到跨业务问题：用户问题属于{cross_business_info['detected']}，当前会话是{cross_business_info['current']}")
                prompt_parts.append(f"2. ✅ 知识库检索范围仅限{cross_business_info['current']}业务，禁止引用{cross_business_info['detected']}知识库内容")
                prompt_parts.append(f"3. ✅ 如信息不足，需友好说明业务限制并建议转接到{cross_business_info['detected']}客服")
                prompt_parts.append(f"4. ✅ 回答中绝对不要出现：\"根据...\"、\"您可以...\"、\"关于您问的...\"等语句")
                prompt_parts.append(f"5. ✅ 直接给出答案，就像人工客服一样自然简洁")
            else:
                prompt_parts.append(f"1. ✅ 用户问题是否属于{business_type}范围？")
                prompt_parts.append(f"2. ✅ 如果属于，直接回答问题，不要重复问题，不要说明判断过程")
                prompt_parts.append(f"3. ✅ 如果不属于（完全无关话题），立即拒绝")
                prompt_parts.append(f"4. ✅ 回答中绝对不要出现：\"根据...\"、\"您可以...\"、\"关于您问的...\"等语句")
                prompt_parts.append(f"5. ✅ 直接给出答案，就像人工客服一样自然简洁")
            prompt_parts.append(f"\n现在请开始回答用户的问题：")
            prompt_parts.append(f"{'='*80}\n")
            
            base_prompt = "\n".join(prompt_parts)
            
            # 使用MCP服务增强提示词（添加上下文和工具信息）
            try:
                # 添加知识库上下文到MCP
                if kb_context:
                    await mcp_service.add_knowledge_context(final_session_id, kb_context)
                
                # 添加用户消息到MCP上下文
                await mcp_service.add_message_to_context(
                    final_session_id,
                    role="user",
                    content=request.message,
                    metadata={"intent": detected_intent}
                )
                
                # 使用MCP增强提示词
                enhanced_prompt = await mcp_service.enhance_prompt(
                    session_id=final_session_id,
                    base_prompt=base_prompt,
                    include_tools=True  # 包含工具描述
                )
                logger.info(f"✅ MCP提示词增强完成，长度: {len(enhanced_prompt)} 字符")
            except Exception as mcp_error:
                logger.warning(f"⚠️ MCP增强失败，使用原始提示词: {mcp_error}")
                enhanced_prompt = base_prompt
            
            # 7. 调用模型（统一调用大模型）
            logger.info(f"🤖 调用大模型处理文本消息")
            logger.info(f"   - session_id: {final_session_id}")
            logger.info(f"   - prompt长度: {len(enhanced_prompt)} 字符")
            logger.info(f"   - 历史消息数: {history_count}")
            logger.info(f"   - 知识库上下文: {'有' if kb_context else '无'}")
            if potential_cross_business:
                logger.info(f"   - 跨业务问题: 检测到，将智能处理")
            if kb_context:
                logger.info(f"   - 知识库内容预览: {kb_context[:300]}...")
            logger.info(f"   - 用户消息: {request.message[:100]}...")
            logger.info(f"   - 识别意图: {detected_intent}")
            
            # 统一调用大模型处理文本消息（必须调用，不能跳过）
            ai_response = None
            try:
                logger.info(f"🚀 开始调用大模型API")
                logger.info(f"   模型: {llm.model_name}")
                logger.info(f"   API Key: {'已配置' if llm.api_key and llm.api_key != 'your_api_key_here' else '未配置'}")
                logger.info(f"   use_fallback: {llm.use_fallback}")
                logger.info(f"   prompt长度: {len(enhanced_prompt)} 字符")
                logger.info(f"   用户消息: {request.message[:100]}...")
                
                # 检查LLM配置
                if llm.use_fallback:
                    logger.error(f"❌ LLM配置为fallback模式，无法调用真实API！")
                    logger.error(f"   API Key: {llm.api_key[:10] + '...' if llm.api_key else 'None'}")
                    logger.error(f"   请检查MODEL_API_KEY配置是否正确")
                    raise ValueError("LLM配置为fallback模式，无法调用真实API。请检查MODEL_API_KEY配置。")
                
                # 调用LLM（这里必须调用真实API，不应该使用fallback模式）
                logger.info(f"📞 正在调用DashScope API...")
                ai_response = llm._call(enhanced_prompt)
                
                # 确保响应是字符串
                if hasattr(ai_response, 'content'):
                    ai_response = ai_response.content
                elif isinstance(ai_response, dict):
                    ai_response = ai_response.get('content', str(ai_response))
                elif not isinstance(ai_response, str):
                    ai_response = str(ai_response)
                
                # 验证响应不为空（只要响应不为空，就认为API调用成功）
                # 注意：不能简单地通过内容判断是否为fallback，因为LLM可能生成类似的内容
                if not ai_response or (isinstance(ai_response, str) and not ai_response.strip()):
                    logger.error(f"❌ API返回空响应")
                    raise ValueError("API返回空响应，无法继续处理")
                
                # 添加AI响应到MCP上下文
                try:
                    await mcp_service.add_message_to_context(
                        final_session_id,
                        role="assistant",
                        content=ai_response,
                        metadata={"intent": detected_intent, "confidence": 1.0 if kb_context else 0.8}
                    )
                except Exception as mcp_error:
                    logger.warning(f"MCP添加AI消息失败: {mcp_error}")
                    
                logger.info(f"✅ 大模型调用成功，响应长度: {len(ai_response) if ai_response else 0} 字符")
                logger.info(f"   响应预览: {ai_response[:200] if ai_response else '无'}...")
            except ValueError as config_error:
                # 配置错误（如fallback模式），使用更明确的错误提示
                logger.error(f"❌ LLM配置错误: {config_error}")
                ai_response = f"系统配置错误：{str(config_error)}。请联系管理员检查API配置。"
            except Exception as llm_error:
                logger.error(f"❌ LLM调用失败: {llm_error}", exc_info=True)
                import traceback
                logger.error(f"   详细错误堆栈:\n{traceback.format_exc()}")
                # 只有在真正的异常情况下才使用fallback
                logger.warning(f"⚠️ LLM调用异常，使用fallback响应")
                ai_response = _get_intent_based_fallback(detected_intent, request.message)
                logger.info(f"   使用意图相关的fallback响应: {detected_intent}")
            
            processing_time = time.time() - start_time
            
            # 确保AI响应不为空（如果为空，说明API调用失败，应该使用意图相关的fallback）
            if not ai_response or not isinstance(ai_response, str) or not ai_response.strip():
                logger.warning(f"⚠️ AI响应为空或无效，使用意图相关的fallback响应")
                ai_response = _get_intent_based_fallback(detected_intent, request.message)
                logger.info(f"   使用意图: {detected_intent} 的fallback响应")
            
            # 最终验证：确保AI响应不为空（在返回前再次检查）
            if not ai_response or not isinstance(ai_response, str) or not ai_response.strip():
                logger.error(f"❌ AI响应最终验证失败，强制使用fallback响应")
                ai_response = _get_intent_based_fallback(detected_intent, request.message)
            
            logger.info(f"✅ 大模型响应成功, 响应长度: {len(ai_response)} 字符, 耗时: {processing_time:.2f}s")
            logger.info(f"   - 响应预览: {ai_response[:200]}...")
            
            # 6. 保存消息到数据库
            message_id = 0
            user_message_id = None
            try:
                # 保存用户消息
                user_msg = await chat_service._save_message(
                    conversation_id=conversation.id,
                    content=request.message,
                    role=MessageRole.USER,
                    message_type=MessageType.TEXT
                )
                
                # 保存AI响应（再次确保内容不为空）
                ai_content_to_save = ai_response if ai_response and isinstance(ai_response, str) and ai_response.strip() else "您好！我是智能客服助手。请问有什么可以帮助您的吗？"
                
                ai_msg = await chat_service._save_message(
                    conversation_id=conversation.id,
                    content=ai_content_to_save,
                    role=MessageRole.ASSISTANT,
                    message_type=MessageType.TEXT,
                    intent=detected_intent,
                    confidence=1.0 if kb_context else 0.8,
                    processing_time=processing_time,
                    metadata={
                        "model": "qwen-turbo",
                        "rag_enabled": bool(kb_context),
                        "context_length": len(kb_context) if kb_context else 0,
                        "history_count": history_count
                    }
                )
                message_id = ai_msg.id
                user_message_id = user_msg.id
                logger.info(f"✅ 消息已保存到数据库: user_msg_id={user_msg.id}, ai_msg_id={ai_msg.id}")
            except Exception as save_error:
                logger.error(f"❌ 保存消息到数据库失败: {save_error}", exc_info=True)
                user_message_id = None
            
            # 返回前最后一次验证
            final_response = ai_response if ai_response and isinstance(ai_response, str) and ai_response.strip() else "您好！我是智能客服助手。请问有什么可以帮助您的吗？"
            
            # 获取意图标签（后端统一管理）
            from app.core.intent_utils import IntentUtils
            intent_info = IntentUtils.enrich_intent_info(detected_intent)
            
            return ChatResponse(
                message_id=message_id,
                user_message_id=user_message_id,
                response=final_response,
                intent=detected_intent,  # 使用检测到的意图，而不是硬编码 "chat"
                intent_label=intent_info["intent_label"],  # 后端统一管理的意图标签
                confidence=1.0 if kb_context else 0.8,
                session_id=final_session_id,
                processing_time=processing_time,
                metadata={
                    "model": "qwen-turbo",
                    "rag_enabled": bool(kb_context),
                    "context_length": len(kb_context) if kb_context else 0,
                    "history_count": history_count
                }
            )
        except Exception as model_error:
            logger.warning(f"大模型调用失败，使用fallback响应: {model_error}")
            # 根据识别到的意图生成对应的fallback响应
            fallback_response = _get_intent_based_fallback(detected_intent, request.message)
            
            # 获取意图标签（后端统一管理）
            from app.core.intent_utils import IntentUtils
            intent_info = IntentUtils.enrich_intent_info(detected_intent)
            
            return ChatResponse(
                message_id=0,
                user_message_id=None,
                response=fallback_response,
                intent=detected_intent,
                intent_label=intent_info["intent_label"],
                confidence=0.5,
                session_id=request.session_id or str(uuid.uuid4()),
                processing_time=0.0,
                metadata={"error": str(model_error), "fallback": True}
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"消息处理异常: {e}")
        raise HTTPException(status_code=500, detail=f"消息处理失败: {str(e)}")


@router.post("/send-stream")
async def send_message_stream(
    request: ChatRequest,
    db: AsyncSession = Depends(get_async_db),
    redis = Depends(get_redis)
):
    """发送消息并流式返回响应"""
    try:
        chat_service = ChatService(db, redis)
        
        async def generate_response():
            async for chunk in chat_service.process_message_stream(
                session_id=request.session_id,
                message=request.message,
                user_id=request.user_id
            ):
                yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
        
        return StreamingResponse(
            generate_response(),
            media_type="text/plain",
            headers={"Cache-Control": "no-cache"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"流式消息处理失败: {str(e)}")


@router.post("/upload-and-chat", response_model=ChatResponse)
async def upload_and_chat(
    session_id: str = Form(...),
    message: Optional[str] = Form(None),
    user_id: Optional[int] = Form(None),
    files: List[UploadFile] = File(...),
    db: AsyncSession = Depends(get_async_db),
    current_user: Optional[User] = Depends(get_current_user)
):
    """上传文件并进行对话 - 使用RAG增强和MCP上下文管理，支持多文件上传"""
    try:
        # 使用Python标准logging替代structlog
        import logging
        logger = logging.getLogger(__name__)
        
        # 兼容处理：如果只有一个文件，转换为列表
        if not isinstance(files, list):
            files = [files]
        
        logger.info(f"收到文件上传请求: session_id={session_id}, 文件数量={len(files)}, message={message}")
        for idx, f in enumerate(files):
            logger.info(f"  文件{idx+1}: {f.filename}, type={f.content_type}")
        
        # 检查文件列表是否为空
        if not files or len(files) == 0:
            logger.error("文件列表为空")
            raise HTTPException(status_code=400, detail="未提供任何文件")
        
        from app.core.model_manager import get_llm
        from app.services.rag_service import RAGService
        from app.services.mcp_service import MCPService
        import time
        
        # 初始化MCP服务
        mcp_service = MCPService(db)
        
        # 验证所有文件类型
        image_files = []
        audio_files = []
        other_files = []
        
        for f in files:
            if not f.content_type or not f.content_type.startswith(('image/', 'audio/', 'text/', 'application/pdf')):
                logger.error(f"不支持的文件类型: {f.filename}, type={f.content_type}")
                raise HTTPException(status_code=400, detail=f"不支持的文件类型: {f.filename}")
            
            if f.content_type.startswith('image/'):
                image_files.append(f)
            elif f.content_type.startswith('audio/'):
                audio_files.append(f)
            else:
                other_files.append(f)
        
        # 确定主要文件类型（用于决定处理逻辑）
        primary_file = files[0]  # 使用第一个文件作为主要文件类型
        logger.info(f"开始处理文件: 总数={len(files)}, 图片={len(image_files)}, 音频={len(audio_files)}, 其他={len(other_files)}")
        
        # 判断message是否是识别到的实际文字（不是默认值）
        default_audio_messages = ["这是一段语音消息", "发送了一段语音消息", "[语音消息]", "语音消息"]
        is_default_message = False
        if not message or not message.strip():
            is_default_message = True
            if len(image_files) > 0:
                if len(image_files) > 1:
                    message = f"请帮我看看这{len(image_files)}张图片"
                else:
                    message = "请帮我看看这张图片"
            elif len(audio_files) > 0:
                if len(audio_files) > 1:
                    message = f"请帮我处理这{len(audio_files)}段语音消息"
                else:
                    message = "这是一段语音消息"
            else:
                if len(files) > 1:
                    message = f"请查看这{len(files)}个文件"
                else:
                    message = "请查看这个文件"
            logger.info(f"使用默认消息: {message}")
        elif primary_file.content_type.startswith('audio/') and message.strip() in default_audio_messages:
            is_default_message = True
            logger.info(f"检测到默认语音消息，尝试后端语音识别")
        
        llm = get_llm()
        rag_service = RAGService(db)
        start_time = time.time()
        
        # 对于音频文件，如果message是默认值，尝试后端语音识别（将在文件保存后处理）
        recognized_audio_text = ""
        
        try:
            # 构建用户消息内容（如果用户没有输入，使用空字符串，前端会处理显示）
            # 注意：这里不设置默认消息，让前端决定是否显示内容
            user_message = message.strip() if message and message.strip() else ""
            
            # 构建文件描述列表（包含所有文件）
            file_descriptions = []
            for f in files:
                if f.content_type.startswith('image/'):
                    file_descriptions.append(f"图片: {f.filename}")
                elif f.content_type.startswith('audio/'):
                    file_descriptions.append(f"语音: {f.filename}")
                elif f.content_type.startswith('text/'):
                    file_descriptions.append(f"文本文件: {f.filename}")
                else:
                    file_descriptions.append(f"文件: {f.filename}")
            
            file_description = ", ".join(file_descriptions)
            
            # 根据主要文件类型生成不同的提示
            if len(image_files) > 0:
                # 有图片文件
                if len(image_files) == 1 and len(files) == 1:
                    # 只有一张图片
                    if not user_message or user_message.strip() in ["请帮我看看这张图片", "查看图片", "分析图片"]:
                        prompt_context = f"用户上传了一张图片（{primary_file.filename}），请分析图片内容"
                    else:
                        prompt_context = f"用户上传了一张图片（{primary_file.filename}），问题：{user_message}"
                else:
                    # 多张图片或混合文件
                    image_names = [f.filename for f in image_files]
                    if not user_message or user_message.strip() in ["请帮我看看这", "查看图片", "分析图片"]:
                        prompt_context = f"用户上传了{len(image_files)}张图片（{', '.join(image_names[:3])}{'等' if len(image_names) > 3 else ''}），请分析这些图片内容"
                    else:
                        prompt_context = f"用户上传了{len(image_files)}张图片（{', '.join(image_names[:3])}{'等' if len(image_names) > 3 else ''}），问题：{user_message}"
            elif len(audio_files) > 0:
                # 有音频文件
                if not is_default_message:
                    prompt_context = f"用户发送了{len(audio_files)}段语音消息，语音内容已识别为文字：\"{user_message}\"。请根据这个识别文字与用户对话。"
                    logger.info(f"使用前端识别的文字进行对话: {user_message}")
                else:
                    audio_names = [f.filename for f in audio_files]
                    prompt_context = f"用户发送了{len(audio_files)}段语音消息（{', '.join(audio_names[:2])}{'等' if len(audio_names) > 2 else ''}），请友好地回应用户。"
            elif len(other_files) > 0:
                # 其他类型文件（PDF、文本等）
                other_names = [f.filename for f in other_files]
                if user_message and user_message.strip() and user_message.strip() not in ["请分析这个文件", "请查看这个文件", "查看文件", "分析文件"]:
                    # 用户有具体问题
                    prompt_context = f"用户上传了{len(other_files)}个文件（{', '.join(other_names[:3])}{'等' if len(other_names) > 3 else ''}），并询问：{user_message}"
                else:
                    # 用户没有具体问题，要求分析文件
                    prompt_context = f"用户上传了{len(other_files)}个文件（{', '.join(other_names[:3])}{'等' if len(other_names) > 3 else ''}），请分析文件内容"
            else:
                # 默认情况（不应该发生）
                if user_message and user_message.strip():
                    prompt_context = f"用户上传了{len(files)}个文件，问题：{user_message}"
                else:
                    prompt_context = f"用户上传了{len(files)}个文件，请分析文件内容"
            
            # 1. 获取对话历史
            conversation_history = ""
            kb_context = ""  # 知识库上下文（初始化）
            try:
                from app.services.chat_service import ChatService
                from app.core.redis_client import RedisClient
                redis_client = RedisClient()
                chat_service = ChatService(db, redis_client)
                history_messages = await chat_service.get_conversation_messages(
                    session_id=session_id,
                    limit=10,
                    offset=0
                )
                
                if history_messages:
                    history_list = []
                    for msg in history_messages[-10:]:
                        role = "用户" if msg.role == "user" else "助手"
                        history_list.append(f"{role}: {msg.content[:200]}")
                    
                    if history_list:
                        conversation_history = "\n".join(history_list)
                        logger.info(f"获取到对话历史，共{len(history_list)}条消息")
            except Exception as hist_error:
                logger.warning(f"获取对话历史失败（继续处理）: {hist_error}")
            
            # 2. 获取知识库上下文（如果有有效的用户消息）
            kb_context = ""
            # 使用 user_message 而不是原始的 message，因为 user_message 已经处理了默认值
            if user_message and len(user_message.strip()) > 3:
                # 排除默认消息，这些不应该触发知识库检索
                default_messages = ["请分析这个文件", "请查看这个文件", "请帮我看看这张图片", "查看图片", "分析图片", "这是一段语音消息", "发送了一段语音消息", "[语音消息]", "语音消息"]
                if user_message.strip() not in default_messages:
                    kb_context = await rag_service.get_relevant_context(user_message)
                    logger.info(f"知识库检索完成，上下文长度: {len(kb_context) if kb_context else 0}")
                else:
                    logger.info(f"跳过知识库检索（默认消息）: {user_message}")
            
            document_excerpt = ""
            
            # 保存所有文件以便后续处理
            import aiofiles
            from pathlib import Path
            import os
            
            # 确定上传目录 - 优先使用当前工作目录，其次使用相对于文件的路径
            current_dir = Path.cwd()
            
            # 尝试多个可能的uploads路径（修复双backend问题）
            possible_base_dirs = [
                current_dir,  # 当前目录就是backend（优先）
                current_dir.parent,  # 项目根目录
                Path(__file__).parent.parent.parent.parent,  # 相对于文件的路径（项目根目录）
            ]
            
            upload_base_dir = None
            for base_dir in possible_base_dirs:
                # 检查backend/uploads（避免双backend）
                test_upload_dir = base_dir / "backend" / "uploads"
                if test_upload_dir.exists():
                    upload_base_dir = base_dir / "backend"
                    logger.info(f"✅ 找到uploads目录: {test_upload_dir}")
                    break
                # 检查直接uploads
                test_upload_dir = base_dir / "uploads"
                if test_upload_dir.exists():
                    upload_base_dir = base_dir
                    logger.info(f"✅ 找到uploads目录: {test_upload_dir}")
                    break
            
            # 如果都不存在，使用当前目录并创建
            if not upload_base_dir:
                upload_base_dir = current_dir
                logger.warning(f"未找到uploads目录，使用当前目录: {upload_base_dir}")
            
            # 保存所有文件，收集文件信息
            saved_files = []  # 存储保存的文件信息: {file, content, path, url, absolute_path}
            primary_file_info = None  # 主要文件信息（第一个文件）
            
            for file in files:
                # 根据文件类型选择不同的上传目录
                if file.content_type.startswith('audio/'):
                    upload_dir = upload_base_dir / "uploads" / "audio"
                elif file.content_type.startswith('image/'):
                    upload_dir = upload_base_dir / "uploads" / "images"
                else:
                    upload_dir = upload_base_dir / "uploads" / "documents"
                
                upload_dir.mkdir(parents=True, exist_ok=True)
                
                # 生成唯一文件名
                file_extension = Path(file.filename).suffix if file.filename else ""
                unique_filename = f"{uuid.uuid4()}{file_extension}"
                file_path = upload_dir / unique_filename
                
                # 异步保存文件
                file_content = await file.read()
                async with aiofiles.open(file_path, 'wb') as f:
                    await f.write(file_content)
                
                # 获取绝对路径用于后续处理
                absolute_file_path = file_path.resolve()
                
                # 根据文件类型生成URL
                if file.content_type.startswith('audio/'):
                    file_url = f"/uploads/audio/{unique_filename}"
                elif file.content_type.startswith('image/'):
                    file_url = f"/uploads/images/{unique_filename}"
                else:
                    file_url = f"/uploads/documents/{unique_filename}"
                
                file_info = {
                    'file': file,
                    'content': file_content,
                    'path': file_path,
                    'url': file_url,
                    'absolute_path': absolute_file_path,
                    'filename': unique_filename
                }
                saved_files.append(file_info)
                
                # 第一个文件作为主要文件
                if primary_file_info is None:
                    primary_file_info = file_info
                
                logger.info(f"文件已保存: {absolute_file_path}, URL: {file_url}")
            
            # 检查是否有文件被保存
            if not saved_files or primary_file_info is None:
                logger.error("没有文件被成功保存")
                raise HTTPException(status_code=500, detail="文件保存失败")
            
            # 为了兼容后续代码，保留这些变量（使用主要文件的信息）
            file = primary_file_info['file']
            file_content = primary_file_info['content']
            absolute_file_path = primary_file_info['absolute_path']
            file_url = primary_file_info['url']
            
            # 提取文档内容摘要（用于PDF、文本文件）- 处理所有文件，不仅仅是第一个
            document_excerpt = ""
            all_document_excerpts = []  # 存储所有文档的摘要
            
            for saved_file_info in saved_files:
                saved_file = saved_file_info['file']
                saved_file_path = saved_file_info['absolute_path']
                saved_file_content = saved_file_info.get('content', b'')
                
                if saved_file.content_type == 'application/pdf' or saved_file.content_type.startswith('text/'):
                    try:
                        if saved_file.content_type == 'application/pdf':
                            from app.services.multimodal_service import MultimodalService
                            from app.core.redis_client import RedisClient
                            redis_client_for_file = RedisClient()
                            file_processor = MultimodalService(db, redis_client_for_file)
                            pdf_text = await file_processor._process_pdf(str(saved_file_path))
                            if pdf_text and pdf_text.strip():
                                file_excerpt = pdf_text.strip()
                                # 限制每个文件的摘要长度
                                max_file_excerpt = 1000
                                if len(file_excerpt) > max_file_excerpt:
                                    file_excerpt = file_excerpt[:max_file_excerpt] + "..."
                                all_document_excerpts.append(f"文件「{saved_file.filename}」的内容：\n{file_excerpt}")
                                logger.info(f"✅ PDF内容提取成功 ({saved_file.filename})，长度: {len(file_excerpt)}")
                            else:
                                logger.warning(f"⚠️ PDF内容提取为空 ({saved_file.filename})")
                        else:
                            # 文本文件
                            try:
                                if saved_file_content:
                                    file_excerpt = saved_file_content.decode('utf-8', errors='ignore').strip()
                                    if file_excerpt:
                                        max_file_excerpt = 1000
                                        if len(file_excerpt) > max_file_excerpt:
                                            file_excerpt = file_excerpt[:max_file_excerpt] + "..."
                                        all_document_excerpts.append(f"文件「{saved_file.filename}」的内容：\n{file_excerpt}")
                                        logger.info(f"✅ 文本文件内容提取成功 ({saved_file.filename})，长度: {len(file_excerpt)}")
                                    else:
                                        logger.warning(f"⚠️ 文本文件内容为空 ({saved_file.filename})")
                            except Exception as text_error:
                                logger.warning(f"⚠️ 文本文件解码失败 ({saved_file.filename}): {text_error}")
                    except Exception as doc_error:
                        logger.warning(f"⚠️ 文档内容提取失败 ({saved_file.filename}): {doc_error}", exc_info=True)
            
            # 合并所有文档摘要
            if all_document_excerpts:
                document_excerpt = "\n\n".join(all_document_excerpts)
                # 限制总摘要长度
                max_total_excerpt = 3000
                if len(document_excerpt) > max_total_excerpt:
                    document_excerpt = document_excerpt[:max_total_excerpt] + "..."
                logger.info(f"✅ 共提取了{len(all_document_excerpts)}个文件的内容，总长度: {len(document_excerpt)}")
            
            if document_excerpt:
                kb_context = f"{kb_context}\n\n{document_excerpt}" if kb_context else document_excerpt
            
            # 对于音频文件，如果message是默认值，尝试后端语音识别
            logger.info(f"🔍 检查音频识别条件: content_type={file.content_type}, is_default_message={is_default_message}, recognized_audio_text={bool(recognized_audio_text)}")
            if file.content_type.startswith('audio/') and is_default_message and not recognized_audio_text:
                try:
                    from app.services.multimodal_service import MultimodalService
                    from app.core.redis_client import RedisClient
                    from app.core.config import settings
                    
                    # 检查配置
                    logger.info(f"🔑 语音识别配置检查: SPEECH_RECOGNITION_TYPE={settings.SPEECH_RECOGNITION_TYPE}, MODEL_API_KEY={'已配置' if settings.MODEL_API_KEY else '未配置'}")
                    
                    redis_client = RedisClient()
                    multimodal_service = MultimodalService(db, redis_client)
                    
                    logger.info(f"🎤 开始后端语音识别: {absolute_file_path}")
                    logger.info(f"   文件是否存在: {absolute_file_path.exists()}")
                    logger.info(f"   文件大小: {absolute_file_path.stat().st_size if absolute_file_path.exists() else 'N/A'} 字节")
                    
                    recognized_audio_text = await multimodal_service.process_audio(str(absolute_file_path))
                    logger.info(f"🎯 语音识别结果: {recognized_audio_text[:100] if recognized_audio_text else 'None'}...")
                    
                    if recognized_audio_text and recognized_audio_text.strip():
                        # 使用识别到的文字替换默认消息
                        user_message = recognized_audio_text.strip()
                        logger.info(f"✅ 后端语音识别成功，识别内容: {user_message[:100]}...")
                        # 更新prompt_context，使用识别文字
                        prompt_context = f"用户发送了一段语音消息，语音内容已识别为文字：\"{user_message}\"。请根据这个识别文字直接回答用户的问题，就像用户直接输入了这段文字一样。"
                        # 更新file_description，包含识别文字
                        file_description = f"[语音已识别: {user_message}]"
                    else:
                        logger.warning(f"⚠️ 后端语音识别未识别到内容")
                        logger.warning(f"   可能原因：1)音频质量不佳 2)背景噪声过大 3)网络问题 4)识别服务不可用 5)DashScope API密钥问题")
                        # 保持使用默认消息或前端识别的文字
                        if not message or message.strip() in default_audio_messages:
                            # 如果前端也没有识别到，使用空消息，让AI知道是语音但未识别成功
                            user_message = ""  # 空消息，表示语音但未识别
                            prompt_context = f"用户发送了一段语音消息，但语音识别未成功。请用友好、耐心、专业的语气回复用户。"
                        else:
                            # 如果前端识别到了文字，使用前端的文字
                            user_message = message
                            prompt_context = f"用户发送了一段语音消息，语音内容已识别为文字：\"{user_message}\"。请根据这个识别文字直接回答用户的问题。"
                        logger.info(f"使用消息继续处理: user_message='{user_message}', prompt_context长度={len(prompt_context)}")
                except Exception as e:
                    logger.error(f"❌ 后端语音识别过程发生异常: {str(e)}", exc_info=True)
                    logger.error(f"   异常类型: {type(e).__name__}")
                    logger.error(f"   文件路径: {absolute_file_path}")
                    logger.error(f"   请检查: 1)MODEL_API_KEY配置 2)网络连接 3)文件格式 4)DashScope服务状态")
                    # 保持使用默认消息或前端识别的文字
                    if not message or message.strip() in default_audio_messages:
                        user_message = "这是一段语音消息"
                        prompt_context = f"用户发送了一段语音消息，但后端语音识别失败。请用友好、耐心、专业的语气回复用户。"
                    logger.warning(f"语音识别失败，使用默认消息继续处理: {user_message}")
            
            # 3. 构建增强的提示词（文件上传降级模式使用）
            prompt_parts = ["你是智能客服系统的AI助手。"]
            
            # 添加对话历史
            if conversation_history:
                prompt_parts.append(f"\n以下是本次对话的历史记录：\n{conversation_history}\n")
                prompt_parts.append("请基于对话历史来理解和回答当前问题。")
            
            # 添加知识库上下文
            if kb_context:
                prompt_parts.append(f"\n基于以下知识库信息回答用户问题：\n{kb_context}\n")
            
            # 添加当前消息
            if file.content_type.startswith('image/'):
                # 对于图片，构建清晰的提示词（支持多图片）
                if len(image_files) > 1:
                    # 多张图片
                    image_names = [f.filename for f in image_files]
                    if user_message and user_message.strip() and user_message.strip() not in ["请帮我看看这", "查看图片", "分析图片"]:
                        # 用户有具体问题
                        prompt_parts.append(f"\n用户上传了{len(image_files)}张图片（文件名：{', '.join(image_names[:3])}{'等' if len(image_names) > 3 else ''}），并询问：\"{user_message}\"")
                        prompt_parts.append(f"\n请仔细分析所有图片的内容，并根据用户的问题\"{user_message}\"给出专业、详细的回答。可以对比分析多张图片的异同。")
                    else:
                        # 用户没有具体问题，要求完整分析
                        prompt_parts.append(f"\n用户上传了{len(image_files)}张图片（文件名：{', '.join(image_names[:3])}{'等' if len(image_names) > 3 else ''}），要求分析这些图片内容。")
                        prompt_parts.append(f"\n请详细描述每张图片中的内容，包括主要物体、场景、文字等。如果有多张图片，请对比分析它们的异同，并给出专业的综合分析和建议。")
                    prompt_parts.append("\n请用友好、专业的语气回答。")
                    logger.info(f"📷 多图片处理提示词构建完成，图片数量: {len(image_files)}, 用户消息: {user_message}")
                else:
                    # 单张图片
                    if user_message and user_message.strip() and user_message.strip() not in ["请帮我看看这张图片", "查看图片", "分析图片"]:
                        # 用户有具体问题
                        prompt_parts.append(f"\n用户上传了一张图片（文件名：{file.filename}），并询问：\"{user_message}\"")
                        prompt_parts.append(f"\n请仔细分析图片内容，并根据用户的问题\"{user_message}\"给出专业、详细的回答。")
                    else:
                        # 用户没有具体问题，要求完整分析
                        prompt_parts.append(f"\n用户上传了一张图片（文件名：{file.filename}），要求分析图片内容。")
                        prompt_parts.append(f"\n请详细描述图片中的内容，包括主要物体、场景、文字等，并给出专业的分析。")
                    prompt_parts.append("\n请用友好、专业的语气回答。")
                    logger.info(f"📷 单图片处理提示词构建完成，用户消息: {user_message}")
            elif file.content_type.startswith('audio/'):
                # 对于音频，根据识别结果处理
                if recognized_audio_text and recognized_audio_text.strip():
                    # 识别成功，使用识别文字 - 必须调用大模型进行交互
                    prompt_parts.append(f"\n{prompt_context}")
                    prompt_parts.append(f"\n用户通过语音发送了以下内容：\"{user_message}\"")
                    prompt_parts.append(f"\n这是语音识别后的文字内容。请像用户直接输入这段文字一样，理解并回答用户的问题。")
                    prompt_parts.append("\n请用友好、专业的语气，直接回答用户的问题，不要提到语音识别过程。")
                    logger.info(f"✅ 语音识别成功，准备调用大模型交互，识别内容: {user_message[:100]}...")
                elif user_message and user_message.strip() and user_message.strip() not in default_audio_messages:
                    # 前端识别到了文字，使用前端识别文字
                    prompt_parts.append(f"\n{prompt_context}")
                    prompt_parts.append(f"\n请根据用户语音识别的内容（\"{user_message}\"）来理解和回答用户的问题。")
                    prompt_parts.append("\n请用友好、专业的语气，直接回答用户的问题，不要提到无法听到语音。")
                else:
                    # 没有识别到文字，使用prompt_context中已设置的友好提示
                    prompt_parts.append(f"\n{prompt_context}")
                    prompt_parts.append(f"\n请用友好、专业的语气回复用户。建议用户可以使用以下方式：")
                    prompt_parts.append(f"1. 使用文字输入描述问题（推荐）")
                    prompt_parts.append(f"2. 重新录制语音消息，确保环境安静、发音清晰")
                    prompt_parts.append(f"3. 也可以直接发送语音消息，我会尽力理解")
                    prompt_parts.append(f"\n请保持友好、耐心的态度，不要让用户感到不便。")
            else:
                # 对于其他文件类型（PDF、文本等）
                if user_message and user_message.strip() and user_message.strip() not in ["请查看这个文件", "请分析这个文件", "查看文件", "分析文件", "请分析这个文件"]:
                    # 用户有具体问题
                    prompt_parts.append(f"\n{prompt_context}，用户询问：{user_message}")
                    if document_excerpt:
                        prompt_parts.append("\n以下是用户上传文件的部分内容摘录（仅供参考，可能不完整）：")
                        prompt_parts.append(document_excerpt)
                        prompt_parts.append(f"\n请根据上述文件内容和用户的问题\"{user_message}\"，给出专业、详细的回答。")
                    else:
                        # 即使没有提取到内容，也要基于文件名和类型给出回答
                        file_list_str = ", ".join([f.filename for f in files[:3]])
                        if len(files) > 3:
                            file_list_str += f"等{len(files)}个文件"
                        prompt_parts.append(f"\n虽然无法完全提取文件内容，但用户上传了以下文件：{file_list_str}")
                        prompt_parts.append(f"\n请基于文件名和文件类型，尽可能回答用户的问题\"{user_message}\"。如果无法直接回答，请友好地说明情况并提供相关建议或询问更多信息。")
                else:
                    # 用户没有具体问题，要求分析文件
                    prompt_parts.append(f"\n{prompt_context}。")
                    prompt_parts.append("\n用户没有提供具体问题，请主动分析文件内容并给出有用的信息和建议。")
                    if document_excerpt:
                        prompt_parts.append("\n以下是用户上传文件的部分内容摘录：")
                        prompt_parts.append(document_excerpt)
                        prompt_parts.append("\n请基于这些内容，主动分析文件的主要信息、关键点、核心内容，并给出有价值的见解、总结和建议。请用清晰、专业的语言回复。")
                    else:
                        # 没有提取到文件内容，但仍然要给出有意义的回复
                        file_type_desc = "PDF文件" if any(f.content_type == 'application/pdf' for f in files) else "文件"
                        file_list_str = ", ".join([f.filename for f in files[:3]])
                        if len(files) > 3:
                            file_list_str += f"等{len(files)}个文件"
                        prompt_parts.append(f"\n用户上传了{len(files)}个{file_type_desc}：{file_list_str}，但无法完全提取文件内容。")
                        prompt_parts.append("\n请基于文件名和文件类型，给出专业、友好的回复。说明您收到了这些文件，询问用户是否需要特定的帮助，或者建议用户可以描述文件的主要内容或问题，以便更好地协助。")
                        prompt_parts.append("\n请用友好、专业的语气，主动提供有用的信息和建议，让用户感到被关注和帮助。")
                    prompt_parts.append("\n请用友好、专业的语气，主动提供有用的信息。如果文件内容较多，可以重点总结核心要点。")
            
            base_prompt = "\n".join(prompt_parts)
            
            # 使用MCP服务增强提示词（添加上下文和工具信息）
            try:
                # 添加知识库上下文到MCP
                if kb_context:
                    await mcp_service.add_knowledge_context(session_id, kb_context)
                
                # 添加用户消息到MCP上下文（包含文件信息）
                user_message_with_file = user_message
                if file.content_type.startswith('image/'):
                    user_message_with_file = f"用户上传了图片{file.filename}，问题：{user_message}"
                elif file.content_type.startswith('audio/'):
                    user_message_with_file = f"用户上传了语音消息{file.filename}，内容：{user_message}"
                else:
                    user_message_with_file = f"用户上传了文件{file.filename}，说明：{user_message}"
                
                await mcp_service.add_message_to_context(
                    session_id,
                    role="user",
                    content=user_message_with_file,
                    metadata={"file_type": file.content_type, "file_name": file.filename}
                )
                
                # 使用MCP增强提示词
                enhanced_prompt = await mcp_service.enhance_prompt(
                    session_id=session_id,
                    base_prompt=base_prompt,
                    include_tools=True  # 包含工具描述
                )
                logger.info(f"✅ MCP提示词增强完成（文件上传），长度: {len(enhanced_prompt)} 字符")
            except Exception as mcp_error:
                logger.warning(f"⚠️ MCP增强失败（文件上传），使用原始提示词: {mcp_error}")
                enhanced_prompt = base_prompt
            
            # 初始化ai_response变量（确保在所有路径中都有值）
            ai_response = None
            processing_time = None
            
            # 调用模型
            # 对于图片，使用多模态模型
            if file.content_type.startswith('image/'):
                try:
                    from app.core.model_manager import get_vision_llm
                    vision_llm = get_vision_llm()
                    
                    logger.info(f"使用多模态模型处理图片: 总数={len(image_files)}, 主要文件={absolute_file_path}")
                    logger.info(f"用户消息: {user_message}")
                    
                    # 判断用户是否有具体问题（排除默认提示词）
                    default_image_prompts = ["请帮我看看这张图片", "查看图片", "分析图片", "请查看这个文件", "请帮我看看这"]
                    has_specific_question = (user_message and 
                                           user_message.strip() and 
                                           user_message.strip() not in default_image_prompts and
                                           len(user_message.strip()) > 3)
                    
                    if len(image_files) > 1:
                        # 多张图片：处理所有图片并合并结果
                        logger.info(f"📷 处理多张图片（共{len(image_files)}张）")
                        image_descriptions = []
                        all_ocr_texts = []
                        
                        for idx, img_file_info in enumerate([f for f in saved_files if f['file'].content_type.startswith('image/')]):
                            img_path = img_file_info['absolute_path']
                            logger.info(f"  处理图片{idx+1}/{len(image_files)}: {img_file_info['file'].filename}")
                            
                            try:
                                if has_specific_question:
                                    # 对每张图片使用用户问题进行分析
                                    img_desc = vision_llm.analyze_image(str(img_path), user_question=user_message)
                                    image_descriptions.append(f"图片{idx+1}（{img_file_info['file'].filename}）: {img_desc}")
                                else:
                                    # 生成描述和OCR
                                    desc = vision_llm.describe_image(str(img_path))
                                    ocr = vision_llm.ocr_image(str(img_path))
                                    image_descriptions.append(f"图片{idx+1}（{img_file_info['file'].filename}）: {desc}")
                                    if ocr and ocr.strip() and "未检测到文字" not in ocr and "没有文字" not in ocr and "无法识别" not in ocr:
                                        all_ocr_texts.append(f"图片{idx+1}中的文字: {ocr}")
                            except Exception as img_error:
                                logger.error(f"❌ 处理图片{idx+1}失败: {img_error}")
                                image_descriptions.append(f"图片{idx+1}（{img_file_info['file'].filename}）: 处理失败")
                        
                        # 合并所有图片的分析结果
                        combined_desc = "\n\n".join(image_descriptions)
                        if all_ocr_texts:
                            combined_desc += "\n\n" + "\n\n".join(all_ocr_texts)
                        
                        # 无论是否有用户问题，都需要调用大模型基于图片分析结果生成回答
                        if has_specific_question:
                            # 用户有具体问题：基于图片分析结果回答用户问题
                            analysis_prompt = f"""基于以下{len(image_files)}张图片的分析结果，回答用户的问题。

图片分析结果：
{combined_desc}

用户问题：{user_message}

请根据上述图片分析结果，详细回答用户的问题。如果图片分析结果与问题相关，请重点说明。请用友好、专业的语气回答。如果问题与图片内容不直接相关，也请基于图片内容给出相关的回答或建议。"""
                            
                            logger.info(f"📝 准备调用大模型回答用户问题: {user_message[:50]}...")
                        else:
                            # 用户没有具体问题：基于图片分析结果进行综合分析和建议
                            analysis_prompt = f"""以下是{len(image_files)}张图片的详细分析结果：

{combined_desc}

请基于这些图片分析结果，给出专业的综合分析和建议。如果有多张图片，请对比分析它们的异同点、共同主题或关联性。请用友好、专业的语气，详细描述图片内容，并提供有价值的见解和建议。"""
                            
                            logger.info(f"📝 准备调用大模型进行多图片综合分析")
                        
                        try:
                            # 使用同步调用 _call 方法，因为 get_llm() 返回的 QwenLLM 使用 _call 处理字符串prompt
                            llm = get_llm()
                            logger.info(f"调用LLM分析多图片，prompt长度: {len(analysis_prompt)}")
                            
                            # 直接使用 _call 方法（同步调用，接收字符串prompt）
                            ai_response = llm._call(analysis_prompt)
                            
                            # 确保返回的是字符串
                            if hasattr(ai_response, 'content'):
                                ai_response = ai_response.content
                            elif isinstance(ai_response, dict):
                                ai_response = ai_response.get('content', str(ai_response))
                            elif not isinstance(ai_response, str):
                                ai_response = str(ai_response)
                            
                            # 确保响应不为空
                            if not ai_response or not ai_response.strip():
                                logger.warning("⚠️ LLM返回空响应，使用图片分析结果作为fallback")
                                if has_specific_question:
                                    ai_response = f"基于您上传的{len(image_files)}张图片分析，关于您的问题\"{user_message}\"，我发现：\n\n{combined_desc[:500]}..."
                                else:
                                    ai_response = f"📷 共分析了{len(image_files)}张图片：\n\n{combined_desc}"
                            else:
                                logger.info(f"✅ 大模型调用成功，响应长度: {len(ai_response)}")
                        except Exception as llm_error:
                            logger.error(f"❌ 调用大模型失败: {llm_error}", exc_info=True)
                            # 如果调用失败，至少返回图片分析结果
                            if has_specific_question:
                                ai_response = f"📷 基于您上传的{len(image_files)}张图片，关于您的问题\"{user_message}\"，我发现：\n\n{combined_desc[:500]}..."
                            else:
                                ai_response = f"📷 共分析了{len(image_files)}张图片：\n\n{combined_desc}"
                        
                        logger.info(f"✅ 多图片处理完成，最终响应长度: {len(ai_response) if ai_response else 0}")
                    else:
                        # 单张图片：使用原有逻辑
                        if has_specific_question:
                            # 用户有具体问题，使用analyze_image结合问题分析
                            logger.info(f"✅ 用户有具体问题，使用analyze_image分析: {user_message[:50]}...")
                            ai_response = vision_llm.analyze_image(str(absolute_file_path), user_question=user_message)
                            logger.info(f"✅ 多模态模型分析完成，响应长度: {len(ai_response) if ai_response else 0}")
                        else:
                            # 用户没有具体问题，生成完整描述和OCR，然后调用大模型生成统一的回复
                            logger.info("生成完整图片描述和OCR识别，然后调用大模型生成回复")
                            try:
                                description = vision_llm.describe_image(str(absolute_file_path))
                                logger.info(f"✅ 图片描述生成完成，长度: {len(description)}")
                            except Exception as desc_error:
                                logger.error(f"❌ 图片描述生成失败: {desc_error}")
                                description = "无法生成图片描述"
                            
                            try:
                                ocr_text = vision_llm.ocr_image(str(absolute_file_path))
                                logger.info(f"✅ OCR识别完成，长度: {len(ocr_text)}")
                            except Exception as ocr_error:
                                logger.error(f"❌ OCR识别失败: {ocr_error}")
                                ocr_text = "无法识别图片中的文字"
                            
                            # 组合描述和OCR结果
                            combined_image_analysis = description
                            if ocr_text and ocr_text.strip() and "未检测到文字" not in ocr_text and "没有文字" not in ocr_text and "无法识别" not in ocr_text:
                                combined_image_analysis += f"\n\n图片中的文字内容：{ocr_text}"
                            
                            # 调用大模型基于图片分析结果生成统一的回复
                            try:
                                from app.core.model_manager import get_llm
                                text_llm = get_llm()
                                
                                analysis_prompt = f"""用户上传了一张图片，我已经对图片进行了分析：

图片分析结果：
{combined_image_analysis}

请基于这些图片分析结果，用友好、专业的语气生成一个综合性的回复。回复应该：
1. 简要总结图片的主要内容
2. 如果图片中有文字，可以提及关键信息
3. 主动询问用户是否需要进一步的帮助或有什么具体问题
4. 使用自然、友好的语气，就像客服助手一样

请直接给出回复，不要重复"根据图片分析结果"等说明性语句。"""
                                
                                ai_response = text_llm._call(analysis_prompt)
                                
                                # 确保返回的是字符串
                                if hasattr(ai_response, 'content'):
                                    ai_response = ai_response.content
                                elif isinstance(ai_response, dict):
                                    ai_response = ai_response.get('content', str(ai_response))
                                elif not isinstance(ai_response, str):
                                    ai_response = str(ai_response)
                                
                                if not ai_response or not ai_response.strip():
                                    # 如果大模型返回空，使用fallback
                                    if "未检测到文字" in ocr_text or "没有文字" in ocr_text or "无法识别" in ocr_text:
                                        ai_response = f"📷 我已经查看了您上传的图片。{description}\n\n请问有什么可以帮助您的吗？"
                                    else:
                                        ai_response = f"📷 我已经查看了您上传的图片。{description}\n\n📝 图片中的文字：{ocr_text}\n\n请问有什么可以帮助您的吗？"
                                else:
                                    logger.info(f"✅ 大模型生成图片回复成功，响应长度: {len(ai_response)}")
                                    
                            except Exception as llm_error:
                                logger.error(f"❌ 调用大模型生成图片回复失败: {llm_error}")
                                # 如果调用失败，使用简单的组合回复
                                if "未检测到文字" in ocr_text or "没有文字" in ocr_text or "无法识别" in ocr_text:
                                    ai_response = f"📷 我已经查看了您上传的图片。{description}\n\n请问有什么可以帮助您的吗？"
                                else:
                                    ai_response = f"📷 我已经查看了您上传的图片。{description}\n\n📝 图片中的文字：{ocr_text}\n\n请问有什么可以帮助您的吗？"
                            
                            logger.info(f"✅ 图片分析和回复生成完成，响应长度: {len(ai_response)}")
                    
                    processing_time = time.time() - start_time
                    
                    # 验证AI响应
                    if not ai_response or not isinstance(ai_response, str) or not ai_response.strip():
                        logger.warning(f"⚠️ 多模态模型返回空响应，使用fallback")
                        ai_response = f"我收到了您上传的图片 {file.filename}，但分析过程中出现了问题。请尝试重新上传或描述您的问题。"
                    
                except Exception as vision_error:
                    logger.error(f"❌ 多模态模型调用失败: {vision_error}", exc_info=True)
                    logger.warning(f"降级到文本模型: {vision_error}")
                    # 降级到文本模型，使用MCP增强后的提示词
                    logger.info(f"调用文本模型（降级）, prompt长度: {len(enhanced_prompt)}")
                    try:
                        ai_response = llm._call(enhanced_prompt)
                        processing_time = time.time() - start_time
                    except Exception as llm_error:
                        logger.error(f"❌ 文本模型调用也失败: {llm_error}")
                        ai_response = f"我收到了您上传的图片 {file.filename}，但由于技术问题无法进行分析。请稍后重试或联系客服。"
                        processing_time = time.time() - start_time
            else:
                # 非图片文件，使用文本模型，使用MCP增强后的提示词
                logger.info(f"调用文本模型（文件上传）, prompt长度: {len(enhanced_prompt)}")
                try:
                    ai_response = llm._call(enhanced_prompt)
                    processing_time = time.time() - start_time
                    
                    # 确保响应不为空
                    if not ai_response or not isinstance(ai_response, str) or not ai_response.strip():
                        logger.warning("⚠️ 文本模型返回空响应，使用fallback")
                        file_list_str = ", ".join([f.filename for f in files[:2]])
                        if len(files) > 2:
                            file_list_str += f"等{len(files)}个文件"
                        else:
                            file_list_str = files[0].filename if files else "文件"
                        if user_message and user_message.strip():
                            ai_response = f"您好！我收到了您上传的{file_list_str}。关于您的问题\"{user_message}\"，我暂时无法提供详细回答。请稍后重试或提供更多信息。"
                        else:
                            ai_response = f"您好！我收到了您上传的{file_list_str}。请问有什么可以帮助您的吗？您可以描述文件的主要内容或您的问题，我会尽力为您提供帮助。"
                    
                    logger.info(f"✅ 文本模型调用成功，响应长度: {len(ai_response) if ai_response else 0} 字符")
                except Exception as llm_error:
                    logger.error(f"❌ 文本模型调用失败（文件上传）: {llm_error}", exc_info=True)
                    processing_time = time.time() - start_time
                    # 根据文件类型和识别结果生成友好的fallback响应
                    if file.content_type.startswith('audio/'):
                        if recognized_audio_text and recognized_audio_text.strip():
                            # 语音识别成功，但LLM调用失败，使用识别文字生成友好回复
                            user_question = recognized_audio_text.strip()
                            ai_response = f"您好！我收到了您的语音消息，识别内容为：\"{user_question}\"。由于网络连接问题，我暂时无法为您提供详细回答。请稍后重试，或者您也可以直接发送文字消息，我会尽力为您提供帮助。"
                        else:
                            # 语音识别失败，LLM也失败
                            ai_response = f"我收到了您的语音消息 {file.filename}，但由于网络连接问题暂时无法处理。请用文字描述您的问题，或稍后重试。"
                    else:
                        # 其他文件类型
                        file_list_str = ", ".join([f.filename for f in files[:2]])
                        if len(files) > 2:
                            file_list_str += f"等{len(files)}个文件"
                        else:
                            file_list_str = files[0].filename if files else "文件"
                        if user_message and user_message.strip():
                            ai_response = f"您好！我收到了您上传的{file_list_str}。关于您的问题\"{user_message}\"，由于网络连接问题，我暂时无法为您提供详细回答。请稍后重试。"
                        else:
                            ai_response = f"您好！我收到了您上传的{file_list_str}。请问有什么可以帮助您的吗？您可以描述文件的主要内容或您的问题，我会尽力为您提供帮助。"
            
            # 确保多模态响应为字符串
            if isinstance(ai_response, list):
                try:
                    ai_response = "\n".join([
                        (part.get('text') if isinstance(part, dict) and 'text' in part else str(part))
                        for part in ai_response
                    ])
                except Exception:
                    ai_response = str(ai_response)
            
            # 确保AI响应不为空
            if not ai_response or not isinstance(ai_response, str) or not ai_response.strip():
                logger.warning(f"⚠️ AI响应为空或无效，使用fallback响应")
                # 对于图片，使用更专业的fallback
                if file.content_type.startswith('image/'):
                    if user_message and user_message.strip() and user_message.strip() not in ["请帮我看看这张图片", "查看图片", "分析图片"]:
                        ai_response = f"我收到了您上传的图片 {file.filename}，关于\"{user_message}\"的问题。由于技术限制，我暂时无法详细分析这张图片。请稍后重试或联系人工客服。"
                    else:
                        ai_response = f"我收到了您上传的图片 {file.filename}，但由于技术问题暂时无法进行分析。请稍后重试或描述您的具体问题。"
                elif file.content_type.startswith('audio/'):
                    ai_response = f"我收到了您的语音消息 {file.filename}，但由于技术问题暂时无法处理。请用文字描述您的问题，或稍后重试。"
                else:
                    if user_message and user_message.strip():
                        ai_response = f"我收到了您上传的文件 {file.filename}。关于\"{user_message}\"，我很乐意帮助您！请问您需要了解什么具体信息吗？"
                    else:
                        ai_response = f"我收到了您上传的文件 {file.filename}。请问有什么可以帮助您的吗？"

            # 最终验证：确保AI响应不为空（在返回前再次检查）
            if not ai_response or not isinstance(ai_response, str) or not ai_response.strip():
                logger.error(f"❌ 文件上传AI响应最终验证失败，强制使用fallback响应")
                if message and message.strip():
                    ai_response = f"您好！我收到了您的文件 {file.filename}。关于\"{message}\"，我很乐意帮助您！请问您需要了解什么具体信息吗？"
                else:
                    ai_response = f"您好！我收到了您上传的文件 {file.filename}。请问有什么可以帮助您的吗？"
            
            # 确保processing_time有值
            if processing_time is None:
                processing_time = time.time() - start_time
            
            logger.info(f"✅ 大模型响应完成, 响应长度: {len(ai_response) if ai_response else 0} 字符, 耗时: {processing_time:.2f}s")
            logger.info(f"   - 响应预览: {ai_response[:200] if ai_response else '无内容'}...")
            
            # 根据文件类型确定意图
            file_intent = "file_upload"
            if file.content_type.startswith('image/'):
                file_intent = "file_upload_image"
            elif file.content_type.startswith('audio/'):
                file_intent = "file_upload_audio"
            
            # 保存消息到数据库
            message_id = 0
            try:
                from app.models.conversation import MessageRole, MessageType
                # 获取用户ID（优先使用JWT中的用户，否则使用Form中的user_id）
                actual_user_id = current_user.id if current_user else user_id
                
                # 获取或创建对话（传递intent）
                conversation = await chat_service._get_or_create_conversation(
                    session_id, 
                    user_id=actual_user_id,
                    intent=file_intent
                )
                
                # 保存用户消息（文件上传）- 根据文件类型设置正确的message_type
                if file.content_type.startswith('image/'):
                    msg_type = MessageType.IMAGE
                elif file.content_type.startswith('audio/'):
                    msg_type = MessageType.AUDIO
                else:
                    msg_type = MessageType.FILE
                
                # 构建用户消息内容（如果没有输入文字，使用空字符串，让前端只显示文件）
                # 前端会根据file_info来显示文件预览，不需要在content中显示文件名
                user_content_for_db = user_message.strip() if user_message and user_message.strip() else ""
                
                if len(saved_files) > 1:
                    # 多文件时，保存所有文件信息
                    file_info_list = [
                        {
                            "filename": f['file'].filename,
                            "size": len(f['content']),
                            "url": f['url'],
                            "type": f['file'].content_type
                        }
                        for f in saved_files
                    ]
                    file_info_for_db = {
                        "files": file_info_list,
                        "count": len(saved_files)
                    }
                else:
                    # 单文件情况
                    file_info_for_db = {
                        "filename": file.filename,
                        "size": len(file_content),
                        "url": file_url,  # 确保file_url正确保存到数据库
                        "content_type": file.content_type
                    }
                
                user_msg = await chat_service._save_message(
                    conversation_id=conversation.id,
                    content=user_content_for_db,
                    role=MessageRole.USER,
                    message_type=msg_type,
                    file_info=file_info_for_db
                )
                logger.info(f"✅ 用户消息已保存到数据库: ID={user_msg.id}, file_url={file_url}, message_type={msg_type}")
                
                # 保存AI响应（再次确保内容不为空）
                ai_content_to_save = ai_response if ai_response and isinstance(ai_response, str) and ai_response.strip() else f"您好！我收到了您上传的文件 {file.filename}。请问有什么可以帮助您的吗？"
                
                logger.info(f"💾 准备保存AI消息到数据库: content长度={len(ai_content_to_save)}, content预览={ai_content_to_save[:100]}...")
                
                ai_msg = await chat_service._save_message(
                    conversation_id=conversation.id,
                    content=ai_content_to_save,
                    role=MessageRole.ASSISTANT,
                    message_type=MessageType.TEXT,
                    intent=file_intent,
                    confidence=1.0 if kb_context else 0.8,
                    processing_time=processing_time,
                    metadata={
                        "model": "qwen-vl-max" if file.content_type.startswith('image/') else "qwen-turbo",
                        "rag_enabled": bool(kb_context),
                        "file_type": file.content_type,
                        "file_name": file.filename,
                        "file_url": file_url,
                        "file_count": len(saved_files),
                        "all_files": [
                            {
                                "filename": f['file'].filename,
                                "url": f['url'],
                                "type": f['file'].content_type
                            }
                            for f in saved_files
                        ] if len(saved_files) > 1 else None
                    }
                )
                message_id = ai_msg.id
                user_message_id = user_msg.id
                logger.info(f"✅ 文件消息已保存到数据库: user_msg_id={user_msg.id}, ai_msg_id={ai_msg.id}, ai_content长度={len(ai_msg.content) if ai_msg.content else 0}")
            except Exception as save_error:
                logger.warning(f"保存文件消息到数据库失败（继续返回响应）: {save_error}")
                user_message_id = None
            
            # 返回前最后一次验证 - 确保响应不为空
            if not ai_response or not isinstance(ai_response, str) or not ai_response.strip():
                logger.warning("⚠️ AI响应为空，使用fallback响应")
                file_list_str = ", ".join([f.filename for f in files[:2]])
                if len(files) > 2:
                    file_list_str += f"等{len(files)}个文件"
                else:
                    file_list_str = files[0].filename if files else "文件"
                final_response = f"您好！我收到了您上传的{file_list_str}。请问有什么可以帮助您的吗？您可以描述文件的主要内容或您的问题，我会尽力为您提供帮助。"
            else:
                final_response = ai_response
            
            # 添加AI响应到MCP上下文
            try:
                await mcp_service.add_message_to_context(
                    session_id,
                    role="assistant",
                    content=final_response,
                    metadata={"intent": file_intent, "file_type": file.content_type, "file_name": file.filename}
                )
            except Exception as mcp_error:
                logger.warning(f"MCP添加AI消息失败（文件上传）: {mcp_error}")
            
            # 获取意图标签（后端统一管理）
            from app.core.intent_utils import IntentUtils
            intent_info = IntentUtils.enrich_intent_info(file_intent)
            
            # 构建响应，包含文件信息（前端需要）
            # 确保all_files始终是一个数组，包含所有文件的完整信息
            all_files_response = [
                {
                    "filename": f['file'].filename,
                    "url": f['url'],
                    "type": f['file'].content_type
                }
                for f in saved_files
            ]
            
            # 构建file_urls数组（仅包含图片URL，用于前端预览）
            file_urls_response = [f['url'] for f in saved_files if f['file'].content_type.startswith('image/')]
            
            response_dict = {
                "message_id": message_id,
                "user_message_id": user_message_id if 'user_message_id' in locals() else None,
                "response": final_response,
                "intent": file_intent,
                "intent_label": intent_info["intent_label"],
                "confidence": 1.0 if kb_context else 0.8,
                "session_id": session_id,
                "processing_time": processing_time,
                "metadata": {
                    "model": "qwen-vl-max" if file.content_type.startswith('image/') else "qwen-turbo",
                    "rag_enabled": bool(kb_context),
                    "file_type": file.content_type,
                    "file_name": file.filename,
                    "file_url": file_url,
                    "file_count": len(saved_files),
                    "all_files": all_files_response,  # 使用预构建的all_files数组
                    "recognized_text": recognized_audio_text if file.content_type.startswith('audio/') and recognized_audio_text else None
                },
                # 顶层字段，方便前端直接访问（不通过metadata）
                "all_files": all_files_response,
                "file_urls": file_urls_response,
                "file_url": file_url,
                "file_name": file.filename
            }
            
            # 确保metadata中也包含文件信息（双重保障）
            response_dict["metadata"]["file_url"] = file_url
            response_dict["metadata"]["file_name"] = file.filename
            response_dict["metadata"]["file_type"] = file.content_type
            response_dict["metadata"]["file_count"] = len(saved_files)
            
            return ChatResponse(**response_dict)
            
        except Exception as model_error:
            # 获取意图标签（后端统一管理）
            from app.core.intent_utils import IntentUtils
            intent_info = IntentUtils.enrich_intent_info("file_upload")
            
            return ChatResponse(
                message_id=0,
                user_message_id=None,
                response=f"您好！我收到了您上传的文件 {file.filename}。{message if message else '请问有什么可以帮助您的吗？'}",
                intent="file_upload",
                intent_label=intent_info["intent_label"],
                confidence=0.5,
                session_id=session_id,
                processing_time=0.0,
                metadata={"error": str(model_error)}
            )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件处理失败: {str(e)}")


@router.get("/conversations", response_model=List[ConversationResponse])
async def list_conversations(
    user_id: Optional[int] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_async_db),
    current_user: Optional[User] = Depends(get_current_user)
):
    """获取对话列表"""
    try:
        import logging
        logger = logging.getLogger(__name__)
        from app.core.redis_client import RedisClient
        redis_client = RedisClient()
        chat_service = ChatService(db, redis_client)
        # 默认仅返回当前登录用户的对话
        effective_user_id = user_id if user_id is not None else (current_user.id if current_user else None)
        conversations = await chat_service.list_conversations(
            user_id=effective_user_id,
            limit=limit,
            offset=offset
        )
        # 使用model_validate替代from_orm (Pydantic v2)
        logger.info(f"获取到 {len(conversations)} 条对话记录")
        result = []
        for conv in conversations:
            try:
                # 确保所有必要字段存在
                # 获取intent对应的中文标签
                intent_label_map = {
                    "pre_sales": "售前咨询",
                    "after_sales": "售后支持",
                    "order_query": "订单查询",
                    "product_recommend": "产品推荐",
                    "problem_solve": "问题解决",
                    "complaint": "投诉建议",
                    "chat": "闲聊对话"
                }
                intent_label = intent_label_map.get(conv.intent, conv.intent) if conv.intent else None
                
                conv_dict = {
                    "id": conv.id,
                    "title": conv.title,
                    "session_id": conv.session_id,
                    "user_id": conv.user_id,
                    "status": conv.status.value if hasattr(conv.status, 'value') else str(conv.status),
                    "intent": conv.intent,
                    "intent_label": intent_label,  # 添加中文标签
                    "category": conv.category,
                    "priority": conv.priority or 1,
                    "message_count": conv.message_count or 0,
                    "satisfaction_score": conv.satisfaction_score,
                    "metadata": conv.meta_data if hasattr(conv, 'meta_data') else None,
                    "created_at": conv.created_at,
                    "updated_at": conv.updated_at
                }
                
                # 调试：打印每个对话的intent
                logger.debug(f"对话 {conv.id}: title={conv.title}, intent={conv.intent}, intent_label={intent_label}")
                
                result.append(ConversationResponse.model_validate(conv_dict))
            except Exception as parse_error:
                logger.error(f"解析对话记录失败 (id={conv.id}): {parse_error}")
                # 继续处理其他记录，不中断整个请求
                continue
        
        logger.info(f"成功返回 {len(result)} 条对话记录")
        return result
    except Exception as e:
        logger.error(f"获取对话列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取对话列表失败: {str(e)}")


@router.get("/conversations/{session_id}", response_model=ConversationResponse)
async def get_conversation(
    session_id: str,
    db: AsyncSession = Depends(get_async_db)
):
    """获取对话详情"""
    try:
        from app.core.redis_client import RedisClient
        redis_client = RedisClient()
        chat_service = ChatService(db, redis_client)
        conversation = await chat_service.get_conversation(session_id)
        
        if not conversation:
            raise HTTPException(status_code=404, detail="对话不存在")
        
        return ConversationResponse.model_validate(conversation)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取对话失败: {str(e)}")


@router.get("/conversations/{session_id}/messages", response_model=List[MessageResponse])
async def get_conversation_messages(
    session_id: str,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_async_db)
):
    """获取对话消息列表"""
    try:
        import logging
        logger = logging.getLogger(__name__)
        
        from app.core.redis_client import RedisClient
        redis_client = RedisClient()
        chat_service = ChatService(db, redis_client)
        
        logger.info(f"获取对话消息: session_id={session_id}, limit={limit}, offset={offset}")
        
        messages = await chat_service.get_conversation_messages(
            session_id=session_id,
            limit=limit,
            offset=offset
        )
        
        logger.info(f"查询到 {len(messages)} 条消息")
        
        # 手动构建消息字典，确保字段映射正确
        from app.core.intent_utils import IntentUtils
        result = []
        for msg in messages:
            try:
                # 获取意图标签（后端统一管理）
                intent_info = IntentUtils.enrich_intent_info(msg.intent)
                
                msg_dict = {
                    "id": msg.id,
                    "conversation_id": msg.conversation_id,
                    "content": msg.content if msg.content is not None else "",
                    "message_type": msg.message_type.value if hasattr(msg.message_type, 'value') else str(msg.message_type),
                    "role": msg.role.value if hasattr(msg.role, 'value') else str(msg.role),
                    "file_url": msg.file_url,
                    "file_name": msg.file_name,
                    "file_size": msg.file_size,
                    "intent": msg.intent,
                    "intent_label": intent_info["intent_label"],  # 后端统一管理的意图标签
                    "confidence": msg.confidence,
                    "processing_time": msg.processing_time,
                    "metadata": msg.meta_data if hasattr(msg, 'meta_data') else None,
                    "created_at": msg.created_at,
                    "updated_at": msg.updated_at
                }
                result.append(MessageResponse.model_validate(msg_dict))
            except Exception as parse_error:
                logger.error(f"解析消息失败 (id={msg.id}): {parse_error}")
                # 继续处理其他消息
                continue
        
        logger.info(f"成功返回 {len(result)} 条消息")
        return result
        
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"获取消息列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取消息列表失败: {str(e)}")


@router.delete("/conversations/{session_id}")
async def delete_conversation(
    session_id: str,
    db: AsyncSession = Depends(get_async_db),
    current_user: Optional[User] = Depends(get_current_user)
):
    """删除对话（软删除）"""
    try:
        import logging
        logger = logging.getLogger(__name__)
        
        from app.core.redis_client import RedisClient
        redis_client = RedisClient()
        chat_service = ChatService(db, redis_client)
        
        # 检查对话是否存在且属于当前用户（如果已登录）
        conversation = await chat_service.get_conversation(session_id)
        if not conversation:
            raise HTTPException(status_code=404, detail="对话不存在")
        
        # 如果用户已登录，检查对话是否属于该用户
        if current_user and conversation.user_id and conversation.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权删除此对话")
        
        # 执行删除
        success = await chat_service.delete_conversation(session_id)
        if not success:
            raise HTTPException(status_code=500, detail="删除对话失败")
        
        logger.info(f"对话已删除: session_id={session_id}")
        return {"success": True, "message": "对话已删除"}
        
    except HTTPException:
        raise
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"删除对话失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"删除对话失败: {str(e)}")


@router.post("/conversations/{session_id}/close")
async def close_conversation(
    session_id: str,
    db: AsyncSession = Depends(get_async_db)
):
    """关闭对话"""
    try:
        chat_service = ChatService(db, None)
        success = await chat_service.close_conversation(session_id)
        
        if not success:
            raise HTTPException(status_code=404, detail="对话不存在")
        
        return {"message": "对话已关闭", "session_id": session_id}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"关闭对话失败: {str(e)}")


@router.post("/conversations/{session_id}/feedback")
async def submit_feedback(
    session_id: str,
    rating: int = Form(..., ge=1, le=5),
    comment: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_async_db)
):
    """提交对话反馈"""
    try:
        chat_service = ChatService(db, None)
        success = await chat_service.submit_feedback(
            session_id=session_id,
            rating=rating,
            comment=comment
        )
        
        if not success:
            raise HTTPException(status_code=404, detail="对话不存在")
        
        return {"message": "反馈提交成功", "rating": rating}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"提交反馈失败: {str(e)}")


@router.post("/messages/{message_id}/recall")
async def recall_message(
    message_id: int,
    session_id: str = Body(..., embed=True),
    db: AsyncSession = Depends(get_async_db),
    current_user: Optional[User] = Depends(get_current_user)
):
    """撤回消息（仅允许撤回自己的消息）"""
    try:
        import logging
        logger = logging.getLogger(__name__)
        
        from app.core.redis_client import RedisClient
        from sqlalchemy import select, and_
        
        redis_client = RedisClient()
        chat_service = ChatService(db, redis_client)
        
        # 获取消息
        result = await db.execute(
            select(Message).where(Message.id == message_id)
        )
        message = result.scalar_one_or_none()
        
        if not message:
            raise HTTPException(status_code=404, detail="消息不存在")
        
        # 检查消息是否属于用户
        if message.role != MessageRole.USER:
            raise HTTPException(status_code=403, detail="只能撤回自己发送的消息")
        
        # 检查消息是否在2分钟内（只允许撤回2分钟内的消息）
        from datetime import datetime, timezone
        import time
        
        message_time = message.created_at
        logger.info(f"检查消息撤回时间: message_id={message_id}, message_time={message_time}, type={type(message_time)}")
        
        # SQLAlchemy返回的通常是datetime对象
        if isinstance(message_time, datetime):
            # 确保有时区信息
            if message_time.tzinfo is None:
                # 如果没有时区信息，假设是UTC时间
                message_time = message_time.replace(tzinfo=timezone.utc)
                logger.info(f"消息时间无时区信息，已设置为UTC: {message_time}")
        else:
            # 如果是字符串，尝试解析
            try:
                if isinstance(message_time, str):
                    if message_time.endswith('Z'):
                        message_time = message_time.replace('Z', '+00:00')
                    message_time = datetime.fromisoformat(message_time)
                    if message_time.tzinfo is None:
                        message_time = message_time.replace(tzinfo=timezone.utc)
                        logger.info(f"字符串时间解析后无时区，已设置为UTC: {message_time}")
                else:
                    raise HTTPException(status_code=400, detail="消息时间格式错误")
            except Exception as e:
                logger.error(f"解析消息时间失败: {e}, 时间值: {message_time}")
                raise HTTPException(status_code=400, detail="消息时间格式错误")
        
        # 获取当前时间（UTC）
        current_time = datetime.now(timezone.utc)
        
        # 计算时间差（秒）
        time_diff = (current_time - message_time).total_seconds()
        
        logger.info(f"时间差计算: 当前时间={current_time}, 消息时间={message_time}, 时间差={time_diff:.2f}秒 ({time_diff/60:.2f}分钟)")
        
        # 只允许撤回2分钟（120秒）内的消息，允许1秒的误差
        if time_diff > 121:  # 121秒，稍微宽松一点避免边界问题
            minutes_past = int(time_diff // 60)
            seconds_past = int(time_diff % 60)
            error_msg = f"消息发送时间超过2分钟，无法撤回（已过去{minutes_past}分{seconds_past}秒）"
            logger.warning(f"消息撤回失败 - {error_msg}")
            raise HTTPException(
                status_code=403, 
                detail=error_msg
            )
        
        logger.info(f"✅ 消息时间检查通过，可以撤回（时间差: {time_diff:.2f}秒）")
        
        # 获取消息所属的对话
        result = await db.execute(
            select(Conversation).where(Conversation.id == message.conversation_id)
        )
        conversation = result.scalar_one_or_none()
        
        if not conversation:
            raise HTTPException(status_code=404, detail="对话不存在")
        
        # 检查session_id是否匹配
        if conversation.session_id != session_id:
            logger.warning(f"会话ID不匹配: 消息的conversation.session_id={conversation.session_id}, 请求的session_id={session_id}")
            raise HTTPException(status_code=403, detail="会话ID不匹配，无法撤回此消息")
        
        # =================================================================
        # 【优化】权限验证逻辑 - 支持session_id验证
        # =================================================================
        # 新逻辑：
        # 1. 优先验证session_id：如果session_id匹配，允许撤回（无论登录状态）
        # 2. 这样可以处理"登录后发消息，但登录过期时想撤回"的场景
        # 3. session_id能证明是同一个用户/浏览器，安全性足够
        # 
        # 旧逻辑问题：
        # - 登录状态下发的消息，登录过期后无法撤回
        # - 即使session_id匹配也不行，用户体验不好
        # =================================================================
        
        # session_id已经在上面验证过了（第1541-1552行），能走到这里说明session_id匹配
        # 所以这里只需要额外验证：如果有user_id且用户已登录，确认user_id匹配
        
        if conversation.user_id is not None and current_user:
            # 对话有user_id，且用户已登录，验证user_id是否匹配
            if conversation.user_id != current_user.id:
                logger.warning(f"用户ID不匹配: conversation.user_id={conversation.user_id}, current_user.id={current_user.id}")
                raise HTTPException(status_code=403, detail="无权撤回此消息")
            logger.info(f"✅ 用户ID验证通过: user_id={current_user.id}")
        elif conversation.user_id is not None and not current_user:
            # 对话有user_id，但用户未登录（登录过期）
            # 由于session_id已验证通过，允许撤回
            logger.info(f"⚠️ 用户登录已过期，但session_id匹配，允许撤回消息")
        else:
            # 对话没有user_id（访客消息），session_id已验证通过，允许撤回
            logger.info(f"✅ 访客消息，session_id验证通过，允许撤回")
        
        # 删除消息（硬删除）
        from sqlalchemy import delete as sql_delete
        await db.execute(
            sql_delete(Message).where(Message.id == message_id)
        )
        await db.commit()
        
        logger.info(f"消息已撤回: message_id={message_id}, session_id={session_id}")
        
        return {
            "success": True,
            "message": "消息已撤回",
            "message_id": message_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"撤回消息失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"撤回消息失败: {str(e)}")


@router.get("/sessions/new")
async def create_new_session():
    """创建新的会话ID"""
    session_id = str(uuid.uuid4())
    return {"session_id": session_id}


@router.get("/intents")
async def get_available_intents():
    """获取可用的意图列表（后端统一管理）"""
    from app.core.intent_utils import IntentUtils
    intents = IntentUtils.get_available_intents()
    return {"intents": intents}


@router.get("/quick-actions")
async def get_quick_actions():
    """获取快捷操作列表（后端统一管理）"""
    from app.core.intent_utils import IntentUtils
    quick_actions = IntentUtils.get_quick_actions()
    return {"quick_actions": quick_actions}
