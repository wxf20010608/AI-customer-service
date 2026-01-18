"""
RAG (Retrieval-Augmented Generation) 知识库服务
"""
import structlog
import json
from typing import List, Dict, Optional, Tuple
from sqlalchemy import select, or_, and_, func
from sqlalchemy.ext.asyncio import AsyncSession
import numpy as np
import dashscope
from dashscope import TextEmbedding

from app.models.knowledge import KnowledgeBase, FAQ, ProductKnowledge
from app.core.config import settings

logger = structlog.get_logger()


class RAGService:
    """RAG知识库服务 - 支持向量检索和关键词检索混合"""
    
    def __init__(self, db: AsyncSession):
        self.db = db
        self.embedding_enabled = False
        self.embedding_model = "text-embedding-v3"  # DashScope embedding模型
        
        # 初始化embedding API
        if settings.MODEL_API_KEY and settings.MODEL_API_KEY != "sk-2d97e31b3c1a449f92b262c6861f8a74":
            try:
                dashscope.api_key = settings.MODEL_API_KEY
                self.embedding_enabled = True
                logger.info(f"向量检索已启用，模型：{self.embedding_model}")
            except Exception as e:
                logger.warning(f"向量检索初始化失败，将仅使用关键词检索：{e}")
                self.embedding_enabled = False
        
    async def get_embedding(self, text: str) -> Optional[List[float]]:
        """获取文本的向量表示"""
        if not self.embedding_enabled or not text:
            return None
            
        try:

            result = TextEmbedding.call(
                model=self.embedding_model,
                input=text
            )
            if result and result.status_code == 200:
                return result.output['embeddings'][0]['embedding']
            else:
                logger.warning(f"向量生成失败：{result}")
                return None
        except Exception as e:
            logger.error(f"向量生成异常：{e}")
            return None
    
    def cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """计算余弦相似度"""
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        try:
            dot_product = np.dot(vec1, vec2)
            norm1 = np.linalg.norm(vec1)
            norm2 = np.linalg.norm(vec2)
            if norm1 == 0 or norm2 == 0:
                return 0.0
            return float(dot_product / (norm1 * norm2))
        except Exception as e:
            logger.error(f"余弦相似度计算失败：{e}")
            return 0.0
    
    async def search_knowledge(
        self, 
        query: str, 
        category: Optional[str] = None,
        top_k: int = 5,
        use_vector: bool = True  # 是否使用向量检索
    ) -> List[Dict]:
        """搜索知识库（混合检索：向量 + 关键词）
        
        Args:
            query: 查询文本
            category: 知识分类
            top_k: 返回前k个结果
            use_vector: 是否启用向量检索（默认True，fallback到关键词）
            
        Returns:
            知识列表
        """
        try:
            # 构建查询条件
            conditions = [
                KnowledgeBase.is_active == True,
                KnowledgeBase.is_deleted == False
            ]
            
            if category:
                conditions.append(KnowledgeBase.category == category)
            
            # 1. 关键词检索（前置过滤，提高效率）
            keyword_results = []
            query_clean = query.strip()
            
            if query_clean:
                # 对中文查询，使用逐字符匹配；对英文查询，使用空格分词
                has_chinese = any('\u4e00' <= char <= '\u9fff' for char in query_clean)
                
                if has_chinese:
                    # 中文查询：整体模糊匹配
                    conditions.append(
                        or_(
                            KnowledgeBase.title.ilike(f"%{query_clean}%"),
                            KnowledgeBase.content.ilike(f"%{query_clean}%"),
                            KnowledgeBase.tags.ilike(f"%{query_clean}%")
                        )
                    )
                else:
                    # 英文查询：空格分词
                    query_lower = query_clean.lower()
                    keywords = query_lower.split()
                    keyword_conditions = []
                    for keyword in keywords:
                        if keyword:
                            keyword_conditions.append(
                                or_(
                                    KnowledgeBase.title.ilike(f"%{keyword}%"),
                                    KnowledgeBase.content.ilike(f"%{keyword}%"),
                                    KnowledgeBase.tags.ilike(f"%{keyword}%")
                                )
                            )
                    if keyword_conditions:
                        conditions.append(or_(*keyword_conditions))
            
            # 执行关键词查询
            stmt = select(KnowledgeBase).where(
                and_(*conditions)
            ).order_by(
                KnowledgeBase.use_count.desc(),
                KnowledgeBase.helpful_count.desc()
            ).limit(top_k * 2)  # 获取更多候选项
            
            result = await self.db.execute(stmt)
            knowledge_items = result.scalars().all()
            
            if not knowledge_items:
                logger.info(f"知识库搜索完成", query=query, results_count=0)
                return []
            
            # 2. 向量检索（如果启用且候选足够）
            results = []
            
            if use_vector and self.embedding_enabled and len(knowledge_items) >= 2:
                try:
                    # 生成查询向量
                    query_embedding = await self.get_embedding(query)
                    
                    if query_embedding:
                        # 计算每个候选项的向量相似度
                        for item in knowledge_items:
                            # 获取或生成文档向量
                            item_embedding = None
                            
                            if item.embedding:
                                try:
                                    item_embedding = json.loads(item.embedding)
                                except:
                                    pass
                            
                            # 如果向量不存在，生成它（异步生成，缓存结果）
                            if not item_embedding:
                                # 生成向量并保存（优化：批量生成）
                                item_embedding = await self.get_embedding(f"{item.title}\n{item.content[:500]}")
                                if item_embedding:
                                    item.embedding = json.dumps(item_embedding)
                                    await self.db.commit()
                            
                            # 计算相似度
                            vector_score = 0.0
                            keyword_score = self._calculate_relevance(query, item)
                            
                            if item_embedding:
                                vector_score = self.cosine_similarity(query_embedding, item_embedding)
                            
                            # 混合分数：向量70% + 关键词30%
                            final_score = vector_score * 0.7 + min(keyword_score / 10.0, 1.0) * 0.3
                            
                            results.append({
                                "id": item.id,
                                "title": item.title,
                                "content": item.content,
                                "category": item.category,
                                "tags": item.tags,
                                "source": item.source,
                                "relevance_score": final_score,
                                "vector_score": vector_score,
                                "keyword_score": keyword_score
                            })
                except Exception as e:
                    logger.warning(f"向量检索失败，降级到关键词检索：{e}")
                    # Fallback到纯关键词检索
                    use_vector = False
            
            # 3. 关键词检索（Fallback或纯关键词模式）
            if not use_vector or not results:
                for item in knowledge_items:
                    keyword_score = self._calculate_relevance(query, item)
                    results.append({
                        "id": item.id,
                        "title": item.title,
                        "content": item.content,
                        "category": item.category,
                        "tags": item.tags,
                        "source": item.source,
                        "relevance_score": keyword_score,
                        "vector_score": 0.0,
                        "keyword_score": keyword_score
                    })
            
            # 按相关性排序
            results.sort(key=lambda x: x["relevance_score"], reverse=True)
            results = results[:top_k]  # 取前k个
            
            logger.info(f"知识库搜索完成", query=query, results_count=len(results), 
                       use_vector=use_vector and self.embedding_enabled)
            return results
            
        except Exception as e:
            logger.error("知识库搜索失败", error=str(e))
            return []
    
    async def search_faq(
        self,
        question: str,
        category: Optional[str] = None,
        top_k: int = 3
    ) -> List[Dict]:
        """搜索FAQ
        
        Args:
            question: 问题
            category: 分类
            top_k: 返回前k个结果
            
        Returns:
            FAQ列表
        """
        try:
            # 构建查询条件
            conditions = [
                FAQ.is_active == True,
                FAQ.is_deleted == False
            ]
            
            if category:
                conditions.append(FAQ.category == category)
            
            # 关键词匹配
            question_lower = question.lower()
            keywords = question_lower.split()
            
            search_conditions = []
            for keyword in keywords:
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
            ).limit(top_k)
            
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
                    "keywords": item.keywords,
                    "similarity": self._calculate_faq_similarity(question, item)
                })
            
            # 更新使用统计
            for item in faq_items:
                item.ask_count += 1
            await self.db.commit()
            
            # 按相似度排序
            results.sort(key=lambda x: x["similarity"], reverse=True)
            
            logger.info(f"FAQ搜索完成", question=question, results_count=len(results))
            return results
            
        except Exception as e:
            logger.error("FAQ搜索失败", error=str(e))
            return []
    
    async def search_product_knowledge(
        self,
        query: str,
        product_id: Optional[int] = None,
        top_k: int = 3
    ) -> List[Dict]:
        """搜索产品知识
        
        Args:
            query: 查询文本
            product_id: 产品ID
            top_k: 返回前k个结果
            
        Returns:
            产品知识列表
        """
        try:
            conditions = [
                ProductKnowledge.is_active == True,
                ProductKnowledge.is_deleted == False
            ]
            
            if product_id:
                conditions.append(ProductKnowledge.product_id == product_id)
            
            # 关键词匹配
            query_lower = query.lower()
            keywords = query_lower.split()
            
            search_conditions = []
            for keyword in keywords:
                search_conditions.append(
                    or_(
                        ProductKnowledge.product_name.ilike(f"%{keyword}%"),
                        ProductKnowledge.description.ilike(f"%{keyword}%"),
                        ProductKnowledge.features.ilike(f"%{keyword}%")
                    )
                )
            
            if search_conditions:
                conditions.append(or_(*search_conditions))
            
            stmt = select(ProductKnowledge).where(
                and_(*conditions)
            ).limit(top_k)
            
            result = await self.db.execute(stmt)
            products = result.scalars().all()
            
            results = []
            for item in products:
                results.append({
                    "id": item.id,
                    "product_id": item.product_id,
                    "product_name": item.product_name,
                    "description": item.description,
                    "features": item.features,
                    "specs": item.specs,
                    "usage": item.usage,
                    "faq": item.faq
                })
            
            logger.info(f"产品知识搜索完成", query=query, results_count=len(results))
            return results
            
        except Exception as e:
            logger.error("产品知识搜索失败", error=str(e))
            return []
    
    async def get_relevant_context(
        self,
        query: str,
        intent: str = "general",
        category: Optional[str] = None,
        max_tokens: int = 1000,
        strict_category: bool = True  # 严格模式：只搜索指定分类，不进行全库搜索
    ) -> str:
        """获取相关上下文用于RAG
        
        Args:
            query: 用户查询
            intent: 意图类型
            category: 知识库分类（可选）
            max_tokens: 最大token数
            
        Returns:
            上下文文本
        """
        context_parts = []
        
        try:
            # 1. 搜索FAQ（如果指定了category且strict_category=True，也要按分类过滤）
            faq_category = category if (strict_category and category) else None
            faq_results = await self.search_faq(query, category=faq_category, top_k=2)
            if faq_results:
                context_parts.append("## 常见问题")
                for faq in faq_results[:2]:
                    context_parts.append(f"Q: {faq['question']}")
                    context_parts.append(f"A: {faq['answer']}\n")
            
            # 2. 搜索知识库（如果strict_category=True，严格按分类搜索，不进行全库搜索）
            kb_results = await self.search_knowledge(query, category=category if strict_category else None, top_k=2)
            if kb_results:
                context_parts.append("## 相关知识")
                for kb in kb_results[:2]:
                    context_parts.append(f"- {kb['title']}")
                    content = kb['content'][:200] + "..." if len(kb['content']) > 200 else kb['content']
                    context_parts.append(f"  {content}\n")
            
            # 3. 如果是产品相关，搜索产品知识
            if "产品" in query or "推荐" in query or intent == "product_recommendation":
                product_results = await self.search_product_knowledge(query, top_k=1)
                if product_results:
                    context_parts.append("## 产品信息")
                    for prod in product_results[:1]:
                        context_parts.append(f"产品：{prod['product_name']}")
                        if prod['description']:
                            context_parts.append(f"描述：{prod['description']}")
            
            context = "\n".join(context_parts)
            
            # 控制长度
            if len(context) > max_tokens * 4:  # 粗略估计
                context = context[:max_tokens * 4]
            
            return context
            
        except Exception as e:
            logger.error("获取上下文失败", error=str(e))
            return ""
    
    def _calculate_relevance(self, query: str, knowledge: KnowledgeBase) -> float:
        """计算相关性分数（简单的关键词匹配）"""
        score = 0.0
        
        # 判断是否包含中文字符
        has_chinese = any('\u4e00' <= char <= '\u9fff' for char in query)
        
        if has_chinese:
            # 中文：直接匹配，不使用lower()
            # 标题匹配
            if query in knowledge.title:
                score += 3.0
            
            # 内容匹配
            if query in knowledge.content:
                score += 2.0
            
            # 标签匹配
            if knowledge.tags and query in knowledge.tags:
                score += 1.5
        else:
            # 英文：转换为小写并分词
            query_lower = query.lower()
            
            # 标题匹配
            if query_lower in knowledge.title.lower():
                score += 3.0
            
            # 内容匹配
            if query_lower in knowledge.content.lower():
                score += 2.0
            
            # 标签匹配
            if knowledge.tags and query_lower in knowledge.tags.lower():
                score += 1.5
            
            # 关键词分词匹配
            keywords = query_lower.split()
            for keyword in keywords:
                if len(keyword) > 2:  # 忽略太短的词
                    if keyword in knowledge.title.lower():
                        score += 0.5
                    if keyword in knowledge.content.lower():
                        score += 0.3
        
        # 考虑使用统计
        score += knowledge.use_count * 0.01
        score += knowledge.helpful_count * 0.02
        
        return score
    
    def _calculate_faq_similarity(self, question: str, faq: FAQ) -> float:
        """计算FAQ相似度"""
        score = 0.0
        question_lower = question.lower()
        
        # 问题完全匹配
        if question_lower == faq.question.lower():
            return 1.0
        
        # 问题包含匹配
        if question_lower in faq.question.lower():
            score += 0.8
        
        if faq.question.lower() in question_lower:
            score += 0.6
        
        # 关键词匹配
        if faq.keywords:
            keywords = faq.keywords.lower().split(',')
            for keyword in keywords:
                keyword = keyword.strip()
                if keyword and keyword in question_lower:
                    score += 0.2
        
        # 分词匹配
        q_words = set(question_lower.split())
        faq_words = set(faq.question.lower().split())
        common_words = q_words & faq_words
        if common_words:
            score += len(common_words) * 0.1
        
        return min(score, 1.0)
    
    async def add_knowledge(
        self,
        title: str,
        content: str,
        category: Optional[str] = None,
        tags: Optional[str] = None,
        source: Optional[str] = None
    ) -> KnowledgeBase:
        """添加知识"""
        knowledge = KnowledgeBase(
            title=title,
            content=content,
            category=category,
            tags=tags,
            source=source
        )
        
        self.db.add(knowledge)
        await self.db.commit()
        await self.db.refresh(knowledge)
        
        logger.info(f"添加知识成功", id=knowledge.id, title=title)
        return knowledge
    
    async def add_faq(
        self,
        question: str,
        answer: str,
        category: Optional[str] = None,
        keywords: Optional[str] = None,
        priority: int = 0
    ) -> FAQ:
        """添加FAQ"""
        faq = FAQ(
            question=question,
            answer=answer,
            category=category,
            keywords=keywords,
            priority=priority
        )
        
        self.db.add(faq)
        await self.db.commit()
        await self.db.refresh(faq)
        
        logger.info(f"添加FAQ成功", id=faq.id, question=question[:50])
        return faq

