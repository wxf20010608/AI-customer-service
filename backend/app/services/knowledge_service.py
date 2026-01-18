"""
知识库服务
"""
from typing import Dict, Any, List, Optional
import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, and_

from app.core.redis_client import RedisClient
from app.models.knowledge import KnowledgeBase, FAQ, ProductKnowledge

logger = structlog.get_logger()


class KnowledgeService:
    """知识库服务类"""
    
    def __init__(self, db: AsyncSession, redis: RedisClient):
        self.db = db
        self.redis = redis
        logger.info("KnowledgeService initialized")
    
    async def search(self, query: str, limit: int = 5) -> Dict[str, Any]:
        """搜索知识库（统一入口）
        
        Args:
            query: 查询文本
            limit: 返回数量限制
            
        Returns:
            搜索结果字典，包含faqs和knowledge_base
        """
        try:
            # 搜索FAQ
            faqs = await self.search_faq(query, limit=limit)
            
            # 搜索知识库
            kb_items = await self.search_knowledge_base(query, limit=limit)
            
            return {
                "faqs": faqs,
                "knowledge_base": kb_items
            }
            
        except Exception as e:
            logger.error("知识库搜索失败", error=str(e))
            return {"faqs": [], "knowledge_base": []}
    
    async def search_faq(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """搜索FAQ
        
        Args:
            query: 查询文本
            limit: 返回数量限制
            
        Returns:
            FAQ列表
        """
        try:
            logger.info("搜索FAQ", query=query, limit=limit)
            
            # 构建查询条件
            conditions = [
                FAQ.is_active == True,
                FAQ.is_deleted == False
            ]
            
            # 关键词匹配
            query_lower = query.lower()
            keywords = query_lower.split()
            
            # 构建搜索条件
            search_conditions = []
            for keyword in keywords:
                if len(keyword) > 1:  # 忽略单字符
                    search_conditions.append(
                        or_(
                            FAQ.question.ilike(f"%{keyword}%"),
                            FAQ.answer.ilike(f"%{keyword}%"),
                            FAQ.keywords.ilike(f"%{keyword}%")
                        )
                    )
            
            if search_conditions:
                conditions.append(or_(*search_conditions))
            
            # 执行查询
            stmt = select(FAQ).where(
                and_(*conditions)
            ).order_by(
                FAQ.priority.desc(),
                FAQ.ask_count.desc()
            ).limit(limit)
            
            result = await self.db.execute(stmt)
            faq_items = result.scalars().all()
            
            # 转换为字典
            results = []
            for item in faq_items:
                results.append({
                    "id": item.id,
                    "question": item.question,
                    "answer": item.answer,
                    "category": item.category,
                    "keywords": item.keywords
                })
            
            logger.info(f"FAQ搜索完成", found=len(results))
            return results
            
        except Exception as e:
            logger.error("FAQ搜索失败", error=str(e))
            return []
    
    async def search_knowledge_base(
        self, 
        query: str, 
        category: Optional[str] = None,
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """搜索知识库
        
        Args:
            query: 查询文本
            category: 类别筛选（可选）
            limit: 返回数量限制
            
        Returns:
            知识库条目列表
        """
        try:
            logger.info("搜索知识库", query=query, category=category)
            
            # 构建查询条件
            conditions = [
                KnowledgeBase.is_active == True,
                KnowledgeBase.is_deleted == False
            ]
            
            if category:
                conditions.append(KnowledgeBase.category == category)
            
            # 关键词匹配
            query_lower = query.lower()
            keywords = query_lower.split()
            
            # 构建搜索条件
            search_conditions = []
            for keyword in keywords:
                if len(keyword) > 1:  # 忽略单字符
                    search_conditions.append(
                        or_(
                            KnowledgeBase.title.ilike(f"%{keyword}%"),
                            KnowledgeBase.content.ilike(f"%{keyword}%"),
                            KnowledgeBase.tags.ilike(f"%{keyword}%")
                        )
                    )
            
            if search_conditions:
                conditions.append(or_(*search_conditions))
            
            # 执行查询
            stmt = select(KnowledgeBase).where(
                and_(*conditions)
            ).order_by(
                KnowledgeBase.use_count.desc(),
                KnowledgeBase.helpful_count.desc()
            ).limit(limit)
            
            result = await self.db.execute(stmt)
            kb_items = result.scalars().all()
            
            # 转换为字典
            results = []
            for item in kb_items:
                results.append({
                    "id": item.id,
                    "title": item.title,
                    "content": item.content,
                    "category": item.category,
                    "tags": item.tags,
                    "source": item.source
                })
            
            logger.info(f"知识库搜索完成", found=len(results))
            return results
            
        except Exception as e:
            logger.error("知识库搜索失败", error=str(e))
            return []
    
    async def get_relevant_context(
        self, 
        query: str, 
        max_results: int = 3
    ) -> str:
        """获取相关上下文信息
        
        Args:
            query: 查询文本
            max_results: 最大返回数量
            
        Returns:
            组合的上下文文本
        """
        try:
            # 首先搜索FAQ
            faqs = await self.search_faq(query, limit=max_results)
            
            # 搜索知识库
            kb_items = await self.search_knowledge_base(query, limit=max_results)
            
            context_parts = []
            
            # 组合FAQ结果
            if faqs:
                faq_text = "\n".join([
                    f"Q: {faq['question']}\nA: {faq['answer']}" 
                    for faq in faqs
                ])
                context_parts.append(f"相关FAQ:\n{faq_text}")
            
            # 组合知识库结果
            if kb_items:
                kb_text = "\n".join([
                    f"- {item['title']}: {item['content']}" 
                    for item in kb_items
                ])
                context_parts.append(f"相关知识:\n{kb_text}")
            
            return "\n\n".join(context_parts) if context_parts else ""
            
        except Exception as e:
            logger.error("Failed to get relevant context", error=str(e))
            return ""
    
    async def add_faq(
        self, 
        question: str, 
        answer: str, 
        category: Optional[str] = None
    ) -> Dict[str, Any]:
        """添加FAQ
        
        Args:
            question: 问题
            answer: 答案
            category: 类别（可选）
            
        Returns:
            操作结果
        """
        try:
            # TODO: 实现FAQ添加
            logger.info("Adding FAQ", question=question[:50])
            
            return {
                "success": True,
                "message": "FAQ添加功能待实现"
            }
            
        except Exception as e:
            logger.error("Failed to add FAQ", error=str(e))
            return {
                "success": False,
                "message": f"添加FAQ失败: {str(e)}"
            }
    
    async def update_knowledge_base(
        self,
        title: str,
        content: str,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """更新知识库
        
        Args:
            title: 标题
            content: 内容
            category: 类别（可选）
            tags: 标签列表（可选）
            
        Returns:
            操作结果
        """
        try:
            # TODO: 实现知识库更新
            logger.info("Updating knowledge base", title=title)
            
            return {
                "success": True,
                "message": "知识库更新功能待实现"
            }
            
        except Exception as e:
            logger.error("Failed to update knowledge base", error=str(e))
            return {
                "success": False,
                "message": f"更新知识库失败: {str(e)}"
            }

