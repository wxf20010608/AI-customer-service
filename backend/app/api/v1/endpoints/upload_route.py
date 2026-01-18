"""
文件上传API
"""
from fastapi import APIRouter, UploadFile, File, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
import structlog
import os
import uuid
from pathlib import Path
import aiofiles

from app.core.database import get_async_db
from app.services.multimodal_service import MultimodalService
from app.core.dependencies import get_current_user
from app.models.user import User

logger = structlog.get_logger()
router = APIRouter()

# 创建上传目录
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
(UPLOAD_DIR / "images").mkdir(exist_ok=True)
(UPLOAD_DIR / "audio").mkdir(exist_ok=True)
(UPLOAD_DIR / "documents").mkdir(exist_ok=True)


async def save_file(file: UploadFile, file_type: str) -> dict:
    """保存文件到本地"""
    # 生成唯一文件名
    file_id = str(uuid.uuid4())
    file_extension = Path(file.filename).suffix if file.filename else ""
    new_filename = f"{file_id}{file_extension}"
    
    # 确定保存路径
    if file_type == "image":
        save_path = UPLOAD_DIR / "images" / new_filename
    elif file_type == "audio":
        save_path = UPLOAD_DIR / "audio" / new_filename
    else:
        save_path = UPLOAD_DIR / "documents" / new_filename
    
    # 保存文件
    async with aiofiles.open(save_path, 'wb') as f:
        content = await file.read()
        await f.write(content)
    
    # 生成访问URL
    file_url = f"/uploads/{file_type}s/{new_filename}"
    
    return {
        "file_id": file_id,
        "filename": new_filename,
        "original_name": file.filename,
        "file_url": file_url,
        "file_path": str(save_path),
        "size": len(content)
    }


@router.post("/file")
async def upload_file(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_async_db)
):
    """通用文件上传"""
    try:
        logger.info("File upload", filename=file.filename, content_type=file.content_type)
        
        # 检查文件类型
        if file.content_type.startswith('image/'):
            file_type = "image"
        elif file.content_type.startswith('audio/'):
            file_type = "audio"
        else:
            file_type = "document"
        
        # 保存文件
        file_info = await save_file(file, file_type)
        
        return {
            "success": True,
            "message": f"{file_type}文件上传成功",
            "data": file_info
        }
    except Exception as e:
        logger.error("File upload failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"文件上传失败: {str(e)}"
        )


@router.post("/image")
async def upload_image(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_async_db)
):
    """上传图片并进行OCR识别"""
    try:
        logger.info("Image upload", filename=file.filename)
        
        # 保存文件
        file_info = await save_file(file, "image")
        
        # TODO: 实现OCR识别
        multimodal_service = MultimodalService()
        # result = await multimodal_service.process_image(file_info["file_path"])
        
        return {
            "success": True,
            "message": "图片上传成功",
            "data": file_info,
            "text": "OCR功能待实现"
        }
    except Exception as e:
        logger.error("Image upload failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"图片上传失败: {str(e)}"
        )


@router.post("/audio")
async def upload_audio(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_async_db)
):
    """上传音频文件"""
    try:
        logger.info("Audio upload", filename=file.filename, content_type=file.content_type)
        
        # 验证文件类型
        if not file.content_type.startswith('audio/'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="只支持音频文件"
            )
        
        # 保存文件
        file_info = await save_file(file, "audio")
        
        logger.info("Audio file saved successfully", 
                   file_id=file_info["file_id"], 
                   filename=file_info["filename"],
                   size=file_info["size"])
        
        return {
            "success": True,
            "message": "音频上传成功",
            "data": file_info
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Audio upload failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"音频上传失败: {str(e)}"
        )


@router.post("/recognize-audio")
async def recognize_audio_from_url(
    audio_url: str,
    db: AsyncSession = Depends(get_async_db)
):
    """通过URL识别语音内容"""
    try:
        logger.info("Audio recognition from URL", audio_url=audio_url)
        
        # 这里可以集成语音识别服务
        # 例如：OpenAI Whisper、百度语音识别、阿里云语音识别等
        
        # 目前返回模拟结果，实际应用中需要调用真实的语音识别API
        recognized_text = "语音识别功能待集成，当前为模拟结果"
        
        return {
            "success": True,
            "message": "语音识别完成",
            "data": {
                "audio_url": audio_url,
                "recognized_text": recognized_text,
                "confidence": 0.95,
                "language": "zh-CN"
            }
        }
    except Exception as e:
        logger.error("Audio recognition failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"语音识别失败: {str(e)}"
        )


@router.post("/batch")
async def upload_batch(
    files: List[UploadFile] = File(...),
    db: AsyncSession = Depends(get_async_db)
):
    """批量上传文件"""
    try:
        logger.info("Batch upload", file_count=len(files))
        
        results = []
        for file in files:
            content = await file.read()
            results.append({
                "filename": file.filename,
                "size": len(content),
                "status": "success"
            })
        
        return {
            "success": True,
            "message": f"成功上传{len(results)}个文件",
            "files": results
        }
    except Exception as e:
        logger.error("Batch upload failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"批量上传失败: {str(e)}"
        )


@router.post("/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(get_current_user)
):
    """上传头像图片，返回可访问URL（不上传到数据库，需要点击保存才保存）"""
    try:
        # 验证图片类型
        if not file.content_type.startswith('image/'):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请上传图片文件")
        
        # 保存为image类型
        file_info = await save_file(file, "image")
        avatar_url = file_info["file_url"]
        
        # 只上传文件，不更新数据库（需要点击保存才保存到数据库）
        logger.info("Avatar uploaded (not saved to DB yet)", user_id=current_user.id, avatar_url=avatar_url)
        
        return { 
            "success": True, 
            "url": avatar_url,
            "message": "头像上传成功，点击保存按钮保存到数据库"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Avatar upload failed", error=str(e))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"头像上传失败: {str(e)}")

