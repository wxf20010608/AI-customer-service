"""
意图工具模块 - 统一管理意图相关的业务逻辑
"""
from typing import Optional, Dict, List


class IntentUtils:
    """意图工具类 - 统一管理意图映射和显示逻辑"""
    
    # 意图标签映射表（统一管理，避免前端后端不一致）
    INTENT_LABELS = {
        "order_query": "订单查询",
        "order_cancel": "订单取消",
        "order_status": "订单查询",
        "product_recommend": "产品推荐",
        "product_info": "产品信息",
        "problem_solve": "问题解决",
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
    
    # 快捷操作列表（由后端统一管理）
    QUICK_ACTIONS = [
        {"text": "查询订单状态", "intent": "order_query", "icon": "Order"},
        {"text": "产品推荐", "intent": "product_recommend", "icon": "Shopping"},
        {"text": "技术支持", "intent": "problem_solve", "icon": "Tools"},
        {"text": "投诉建议", "intent": "complaint", "icon": "Message"},
        {"text": "售前问题", "intent": "pre_sales", "icon": "QuestionFilled"},
        {"text": "售后问题", "intent": "after_sales", "icon": "Service"}
    ]
    
    # 可用意图列表（包含详细信息）
    AVAILABLE_INTENTS = [
        {
            "name": "order_query",
            "display": "订单查询",
            "description": "查询订单状态、物流信息、发货情况等",
            "icon": "Order"
        },
        {
            "name": "product_recommend",
            "display": "产品推荐",
            "description": "获取产品推荐、产品比较等",
            "icon": "Shopping"
        },
        {
            "name": "problem_solve",
            "display": "问题解决",
            "description": "解决技术问题、使用问题、故障排除等",
            "icon": "Tools"
        },
        {
            "name": "technical_support",
            "display": "技术支持",
            "description": "技术支持和操作指导",
            "icon": "Tools"
        },
        {
            "name": "complaint",
            "display": "投诉建议",
            "description": "提交投诉、建议或意见反馈",
            "icon": "Message"
        },
        {
            "name": "pre_sales",
            "display": "售前问题",
            "description": "产品信息、产品对比、价格咨询、购买建议等",
            "icon": "QuestionFilled"
        },
        {
            "name": "after_sales",
            "display": "售后问题",
            "description": "退换货、退款、商品质量问题等",
            "icon": "Service"
        },
        {
            "name": "general_chat",
            "display": "闲聊",
            "description": "一般性对话、问候等",
            "icon": "ChatLineRound"
        }
    ]
    
    @classmethod
    def get_intent_label(cls, intent: Optional[str]) -> str:
        """
        获取意图的中文标签
        
        Args:
            intent: 意图名称
            
        Returns:
            意图的中文标签，如果没有匹配则返回意图名称本身
        """
        if not intent:
            return "未知"
        
        return cls.INTENT_LABELS.get(intent, intent)
    
    @classmethod
    def get_business_name(cls, intent: Optional[str]) -> str:
        """
        根据意图获取业务名称（与ChatService保持一致）
        
        Args:
            intent: 意图名称
            
        Returns:
            业务名称
        """
        label = cls.get_intent_label(intent)
        
        # 业务名称映射（用于对话标题等）
        business_map = {
            "订单查询": "订单查询业务",
            "订单取消": "订单取消业务",
            "产品推荐": "产品推荐业务",
            "产品信息": "产品信息业务",
            "问题解决": "问题解决业务",
            "技术支持": "技术支持业务",
            "投诉建议": "投诉建议业务",
            "售前问题": "售前咨询业务",
            "售后问题": "售后支持业务",
            "闲聊": "一般对话",
            "文件上传": "文件上传",
            "图片咨询": "图片咨询",
            "语音咨询": "语音咨询"
        }
        
        return business_map.get(label, label)
    
    @classmethod
    def get_quick_actions(cls) -> List[Dict[str, str]]:
        """
        获取快捷操作列表
        
        Returns:
            快捷操作列表
        """
        return cls.QUICK_ACTIONS.copy()
    
    @classmethod
    def get_available_intents(cls) -> List[Dict[str, str]]:
        """
        获取可用意图列表
        
        Returns:
            可用意图列表
        """
        return cls.AVAILABLE_INTENTS.copy()
    
    @classmethod
    def enrich_intent_info(cls, intent: Optional[str]) -> Dict[str, any]:
        """
        丰富意图信息，返回包含标签等完整信息
        
        Args:
            intent: 意图名称
            
        Returns:
            包含完整信息的意图字典
        """
        if not intent:
            return {
                "intent": None,
                "intent_label": "未知",
                "intent_display": "未知"
            }
        
        # 查找匹配的意图详情
        intent_info = next(
            (i for i in cls.AVAILABLE_INTENTS if i["name"] == intent),
            None
        )
        
        base_info = {
            "intent": intent,
            "intent_label": cls.get_intent_label(intent),
            "intent_display": cls.get_intent_label(intent)
        }
        
        if intent_info:
            base_info.update({
                "intent_description": intent_info.get("description", ""),
                "intent_icon": intent_info.get("icon", "")
            })
        
        return base_info

