"""
从文档导入知识库内容
支持从docx和pdf文件中提取并导入知识库
"""
import asyncio
import sys
from pathlib import Path

try:
    import docx
except ImportError:
    print("缺少 python-docx 依赖，请运行: pip install python-docx")
    sys.exit(1)

try:
    import PyPDF2
except ImportError:
    print("缺少 PyPDF2 依赖，请运行: pip install PyPDF2")
    sys.exit(1)

try:
    import fitz  # pymupdf
except ImportError:
    print("缺少 pymupdf 依赖，请运行: pip install pymupdf")
    sys.exit(1)

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.database import AsyncSessionLocal, init_db
from app.models.knowledge import KnowledgeBase, FAQ
from app.services.rag_service import RAGService
import structlog
import json

logger = structlog.get_logger()


def parse_docx_file(file_path: Path):
    """解析docx文件，提取内容"""
    try:
        doc = docx.Document(file_path)
        text_parts = []
        current_q = None
        current_answer = None
        
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            
            # 检查是否是Q开头（问题）- 支持 "Q："、"Q:" 或 "数字. Q："格式
            is_question = (('Q' in text) and ('：' in text or ':' in text))
            if is_question:
                # 保存之前的问题
                if current_q and current_answer:
                    text_parts.append({
                        'title': current_q,
                        'content': current_answer
                    })
                
                # 新问题
                current_q = text
                current_answer = ""
            elif current_q:
                # 这是答案内容
                if current_answer:
                    current_answer += '\n' + text
                else:
                    current_answer = text
            else:
                # 没有遇到Q，可能是标题或其他内容
                # 检查是否是标题（加粗或特定格式）
                is_title = False
                if para.style.name.startswith('Heading'):
                    is_title = True
                elif para.runs:
                    is_bold = any(run.bold for run in para.runs)
                    if is_bold and len(text) < 100:
                        is_title = True
                
                if is_title:
                    # 先保存当前问题
                    if current_q and current_answer:
                        text_parts.append({
                            'title': current_q,
                            'content': current_answer
                        })
                    current_q = None
                    current_answer = None
                else:
                    # 普通内容，没有Q作为第一个问题
                    pass
        
        # 添加最后的问题
        if current_q and current_answer:
            text_parts.append({
                'title': current_q,
                'content': current_answer
            })
            
        return text_parts
        
    except Exception as e:
        print(f"解析文件 {file_path} 失败: {e}")
        return []


def parse_pdf_file(file_path: Path):
    """解析PDF文件，提取内容"""
    try:
        text_parts = []
        current_q = None
        current_answer = None
        
        # 使用pymupdf解析PDF（更好的中文支持）
        doc = fitz.open(file_path)
        
        for page in doc:
            text = page.get_text()
            lines = text.split('\n')
            
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                
                # 检查是否是Q开头（问题）- 支持 "Q："、"Q:" 或 "数字. Q："格式
                is_question = (('Q' in line) and ('：' in line or ':' in line))
                if is_question:
                    # 保存之前的问题
                    if current_q and current_answer:
                        text_parts.append({
                            'title': current_q,
                            'content': current_answer
                        })
                    
                    # 新问题
                    current_q = line
                    current_answer = ""
                elif current_q:
                    # 这是答案内容
                    if current_answer:
                        current_answer += '\n' + line
                    else:
                        current_answer = line
        
        doc.close()
        
        # 添加最后的问题
        if current_q and current_answer:
            text_parts.append({
                'title': current_q,
                'content': current_answer
            })
            
        return text_parts
        
    except Exception as e:
        print(f"解析PDF文件 {file_path} 失败: {e}")
        return []


async def import_knowledge():
    """导入知识库"""
    # 确保数据库已初始化（忽略已存在的错误）
    try:
        await init_db()
    except Exception as e:
        # 如果数据库已存在，继续执行
        if "already exists" in str(e):
            logger.warning("数据库对象已存在，跳过初始化")
        else:
            raise
    
    # 文档路径
    docs_dir = Path(__file__).parent.parent / "uploads" / "documents"
    
    # 根据文件名分类
    category_mapping = {
        "售前": "售前问题",
        "售后": "售后问题"
    }
    
    async with AsyncSessionLocal() as session:
        imported_count = 0
        skipped_count = 0
        
        # 初始化RAGService用于生成embedding
        rag_service = RAGService(session)
        
        # 先清理旧数据
        from sqlalchemy import select, delete
        stmt = select(KnowledgeBase)
        result = await session.execute(stmt)
        old_items = result.scalars().all()
        if old_items:
            print(f"\n清理旧数据: {len(old_items)} 条")
            for item in old_items:
                await session.delete(item)
            await session.commit()
            print("旧数据已清理")
        
        # 遍历文档目录 (支持docx和pdf)
        for doc_file in docs_dir.glob("*.docx"):
            print(f"\n处理文件: {doc_file.name}")
            
            # 确定分类
            category = "一般问题"
            for keyword, cat in category_mapping.items():
                if keyword in doc_file.name:
                    category = cat
                    break
            
            # 解析文档
            sections = parse_docx_file(doc_file)
            
            if not sections:
                print(f"  警告: 未提取到内容")
                continue
            
            print(f"  提取到 {len(sections)} 个部分")
            
            # 导入每个部分
            for i, section in enumerate(sections, 1):
                try:
                    # 检查是否已存在
                    from sqlalchemy import select
                    stmt = select(KnowledgeBase).where(
                        KnowledgeBase.title == section['title'],
                        KnowledgeBase.category == category
                    )
                    result = await session.execute(stmt)
                    existing = result.scalar_one_or_none()
                    
                    if existing:
                        print(f"  Skip item {i}")
                        skipped_count += 1
                        continue
                    
                    # 生成embedding
                    embedding = await rag_service.get_embedding(section['title'] + " " + section['content'])
                    embedding_json = json.dumps(embedding) if embedding else None
                    
                    # 创建知识库条目
                    kb = KnowledgeBase(
                        title=section['title'],
                        content=section['content'],
                        category=category,
                        tags=f"{category},{doc_file.stem}",
                        source=f"文档导入:{doc_file.name}",
                        embedding=embedding_json
                    )
                    
                    session.add(kb)
                    print(f"  Import item {i}")
                    imported_count += 1
                    
                except Exception as e:
                    print(f"  Failed to import item {i}, error: {str(e)}")
            
            # 提交当前文件的内容
            try:
                await session.commit()
                print(f"  Commit OK")
            except Exception as e:
                print(f"  Commit failed: {str(e)}")
                await session.rollback()
        
        # 遍历PDF文件
        for pdf_file in docs_dir.glob("*.pdf"):
            print(f"\n处理文件: {pdf_file.name}")
            
            # 确定分类
            category = "一般问题"
            for keyword, cat in category_mapping.items():
                if keyword in pdf_file.name:
                    category = cat
                    break
            
            # 解析文档
            sections = parse_pdf_file(pdf_file)
            
            if not sections:
                print(f"  警告: 未提取到内容")
                continue
            
            print(f"  提取到 {len(sections)} 个部分")
            
            # 导入每个部分
            for i, section in enumerate(sections, 1):
                try:
                    # 生成embedding
                    embedding = await rag_service.get_embedding(section['title'] + " " + section['content'])
                    embedding_json = json.dumps(embedding) if embedding else None
                    
                    # 创建知识库条目
                    kb = KnowledgeBase(
                        title=section['title'],
                        content=section['content'],
                        category=category,
                        tags=f"{category},{pdf_file.stem}",
                        source=f"文档导入:{pdf_file.name}",
                        embedding=embedding_json
                    )
                    
                    session.add(kb)
                    print(f"  Import item {i}")
                    imported_count += 1
                    
                except Exception as e:
                    print(f"  Failed to import item {i}, error: {str(e)}")
            
            # 提交当前文件的内容
            try:
                await session.commit()
                print(f"  Commit OK")
            except Exception as e:
                print(f"  Commit failed: {str(e)}")
                await session.rollback()
        
        print(f"\nDone!")
        print(f"  Imported: {imported_count}")
        print(f"  Skipped: {skipped_count}")


if __name__ == "__main__":
    asyncio.run(import_knowledge())

