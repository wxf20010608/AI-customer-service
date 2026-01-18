"""
知识库管理API：重建索引、搜索
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from pathlib import Path
import asyncio

from app.core.database import get_async_db
from app.core.dependencies import required_auth
from app.models.user import User
from app.services.rag_service import RAGService

router = APIRouter()


@router.post("/index")
async def rebuild_index(
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(required_auth)
):
    """重建知识索引（简化版：无向量，仅占位）。
    这里可以扩展：遍历 uploads/documents 下的 .txt/.md，将内容写入 KnowledgeBase。
    """
    try:
        docs_dir = Path("uploads/documents")
        docs_dir.mkdir(parents=True, exist_ok=True)
        indexed_files = []

        # 简化：目前仅返回目录中文件清单，后续可解析入库
        for p in docs_dir.glob("**/*"):
            if p.is_file():
                indexed_files.append(str(p))

        return {"success": True, "message": "重建完成（占位版）", "files": indexed_files}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"重建失败: {str(e)}")


@router.get("/search")
async def search_knowledge(
    q: str,
    top_k: int = 5,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(required_auth)
):
    """搜索知识库与FAQ（关键词匹配版）"""
    rag = RAGService(db)
    kb = await rag.search_knowledge(q, top_k=top_k)
    faq = await rag.search_faq(q, top_k=3)
    return {"success": True, "kb": kb, "faq": faq}


