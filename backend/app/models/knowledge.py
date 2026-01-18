"""
知识库数据模型
"""
from sqlalchemy import Column, String, Integer, Text, DateTime, Boolean, Float, Index
from sqlalchemy.sql import func
from app.core.database import Base


class KnowledgeBase(Base):
    """知识库"""
    __tablename__ = "knowledge_base"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False, comment="知识标题")
    content = Column(Text, nullable=False, comment="知识内容")
    category = Column(String(50), index=True, comment="知识分类")
    tags = Column(String(200), comment="标签，逗号分隔")
    source = Column(String(200), comment="知识来源")
    embedding = Column(Text, comment="向量嵌入，存储为JSON字符串")
    
    # 统计字段
    view_count = Column(Integer, default=0, comment="查看次数")
    use_count = Column(Integer, default=0, comment="使用次数")
    helpful_count = Column(Integer, default=0, comment="有帮助次数")
    
    # 状态
    is_active = Column(Boolean, default=True, comment="是否激活")
    is_deleted = Column(Boolean, default=False, comment="是否删除")
    
    # 时间戳
    created_at = Column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")
    
    # 索引
    __table_args__ = (
        Index('idx_category_active', 'category', 'is_active'),
        Index('idx_created_at', 'created_at'),
    )
    
    def __repr__(self):
        return f"<KnowledgeBase(id={self.id}, title='{self.title}')>"


class FAQ(Base):
    """常见问题"""
    __tablename__ = "faq"
    
    id = Column(Integer, primary_key=True, index=True)
    question = Column(String(500), nullable=False, comment="问题")
    answer = Column(Text, nullable=False, comment="答案")
    category = Column(String(50), index=True, comment="问题分类")
    keywords = Column(String(200), comment="关键词，逗号分隔")
    embedding = Column(Text, comment="向量嵌入")
    
    # 相似度匹配阈值
    similarity_threshold = Column(Float, default=0.7, comment="相似度阈值")
    
    # 统计
    ask_count = Column(Integer, default=0, comment="被问次数")
    helpful_count = Column(Integer, default=0, comment="有帮助次数")
    
    # 优先级
    priority = Column(Integer, default=0, comment="优先级，数字越大越优先")
    
    # 状态
    is_active = Column(Boolean, default=True, comment="是否激活")
    is_deleted = Column(Boolean, default=False, comment="是否删除")
    
    # 时间戳
    created_at = Column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")
    
    # 索引
    __table_args__ = (
        Index('idx_category_active', 'category', 'is_active'),
        Index('idx_priority', 'priority'),
    )
    
    def __repr__(self):
        return f"<FAQ(id={self.id}, question='{self.question[:50]}...')>"


class ProductKnowledge(Base):
    """产品知识"""
    __tablename__ = "product_knowledge"
    
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, index=True, comment="产品ID")
    product_name = Column(String(200), nullable=False, comment="产品名称")
    description = Column(Text, comment="产品描述")
    features = Column(Text, comment="产品特点")
    specs = Column(Text, comment="产品规格")
    usage = Column(Text, comment="使用方法")
    faq = Column(Text, comment="常见问题")
    embedding = Column(Text, comment="向量嵌入")
    
    # 状态
    is_active = Column(Boolean, default=True)
    is_deleted = Column(Boolean, default=False)
    
    # 时间戳
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    
    def __repr__(self):
        return f"<ProductKnowledge(id={self.id}, product_name='{self.product_name}')>"

