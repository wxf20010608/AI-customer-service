"""重新导入知识库，先清除旧数据"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.database import AsyncSessionLocal, init_db
from app.models.knowledge import KnowledgeBase
from sqlalchemy import select, delete

async def reimport():
    async with AsyncSessionLocal() as session:
        # 1. 删除所有旧数据
        print("清除旧知识库数据...")
        await session.execute(delete(KnowledgeBase))
        await session.commit()
        print("✅ 旧数据已清除")
        
        # 2. 重新导入
        print("\n开始重新导入...")
        from import_knowledge_from_docs import import_knowledge
        await import_knowledge()
        print("\n✅ 重新导入完成")
        
        # 3. 验证数据
        stmt = select(KnowledgeBase).where(
            KnowledgeBase.is_active == True,
            KnowledgeBase.is_deleted == False
        )
        result = await session.execute(stmt)
        all_kb = result.scalars().all()
        print(f"\n验证：总共 {len(all_kb)} 条数据")
        for kb in all_kb[:5]:
            print(f"  - {kb.title[:60]}")

if __name__ == "__main__":
    asyncio.run(reimport())

