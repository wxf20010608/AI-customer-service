"""
认证相关API
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from app.core.database import get_async_db
from app.core.dependencies import get_current_user, require_auth
from app.schemas.user import UserCreate, UserResponse, UserLogin, UserLoginResponse, PasswordChange
from app.services.user_service import UserService

logger = structlog.get_logger()
router = APIRouter()


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_async_db)
):
    """用户注册"""
    try:
        logger.info("User registration attempt", username=user_data.username)
        
        user_service = UserService(db)
        result = await user_service.create_user(user_data)
        
        return {
            "success": True,
            "message": "注册成功",
            "data": {
                "user": result["user"]
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Registration failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="注册失败"
        )


@router.post("/login")
async def login(
    login_data: UserLogin,
    db: AsyncSession = Depends(get_async_db)
):
    """用户登录"""
    try:
        logger.info("Login attempt", username=login_data.username)
        
        user_service = UserService(db)
        result = await user_service.authenticate_user(login_data)
        
        return {
            "success": True,
            "message": "登录成功",
            "data": {
                "user": result["user"],
                "access_token": result["tokens"]["access_token"],
                "refresh_token": result["tokens"]["refresh_token"],
                "token_type": result["tokens"]["token_type"]
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Login failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="登录失败"
        )


@router.post("/logout")
async def logout(
    current_user: UserResponse = Depends(require_auth)
):
    """用户登出"""
    # 在实际应用中，这里可以将token加入黑名单
    logger.info("User logged out", user_id=current_user.id)
    return {
        "success": True,
        "message": "登出成功"
    }


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: UserResponse = Depends(require_auth)
):
    """获取当前用户信息"""
    return current_user


@router.post("/change-password")
async def change_password(
    password_data: PasswordChange,
    current_user: UserResponse = Depends(require_auth),
    db: AsyncSession = Depends(get_async_db)
):
    """修改密码"""
    try:
        user_service = UserService(db)
        await user_service.change_password(
            current_user.id,
            password_data.old_password,
            password_data.new_password
        )
        
        return {
            "success": True,
            "message": "密码修改成功"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Password change failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="密码修改失败"
        )


