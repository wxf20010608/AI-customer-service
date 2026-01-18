"""
数据模型包
"""
from .user import User
from .conversation import Conversation, Message
from .knowledge import KnowledgeBase, FAQ, ProductKnowledge

__all__ = [
    "User",
    "Conversation", 
    "Message",
    "KnowledgeBase",
    "FAQ",
    "ProductKnowledge"
]
