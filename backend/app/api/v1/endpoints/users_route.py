"""
用户管理API
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from app.core.database import get_async_db
from app.schemas.user import UserResponse, UserUpdate
from app.services.user_service import UserService
from app.core.dependencies import require_auth
from app.models.user import User

logger = structlog.get_logger()
router = APIRouter()


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    db: AsyncSession = Depends(get_async_db)
):
    """获取用户信息"""
    try:
        user_service = UserService(db)
        user = await user_service.get_user_by_id(user_id)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="用户不存在"
            )
        
        return UserResponse.model_validate(user)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get user", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在"
        )


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    db: AsyncSession = Depends(get_async_db),
    current_user: User = Depends(require_auth)
):
    """更新用户信息（用户名不允许修改）"""
    try:
        # 确保用户只能修改自己的信息，或者管理员可以修改
        if current_user.id != user_id and not current_user.is_admin():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权修改其他用户信息"
            )
        
        user_service = UserService(db)
        updated_user = await user_service.update_user(user_id, user_data)
        
        logger.info("User updated successfully", user_id=user_id)
        
        return UserResponse.model_validate(updated_user)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to update user", error=str(e), user_id=user_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"更新用户信息失败: {str(e)}"
        )


@router.delete("/{user_id}")
async def delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_async_db)
):
    """删除用户（软删除）"""
    try:
        # TODO: 实现用户软删除
        logger.info("Deleting user", user_id=user_id)
        
        return {
            "success": True,
            "message": "用户已删除"
        }
    except Exception as e:
        logger.error("Failed to delete user", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"删除用户失败: {str(e)}"
        )

