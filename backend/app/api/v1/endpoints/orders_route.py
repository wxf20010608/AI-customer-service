"""
订单管理API
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
import structlog

from app.core.database import get_async_db
from app.services.order_service import OrderService

logger = structlog.get_logger()
router = APIRouter()


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_order(
    order_data: dict,
    db: AsyncSession = Depends(get_async_db)
):
    """创建订单"""
    try:
        logger.info("Creating order", data=order_data)
        
        order_service = OrderService(db)
        result = await order_service.create_order(
            user_id=order_data.get("user_id", 1),
            items=order_data.get("items", [])
        )
        
        return result
    except Exception as e:
        logger.error("Failed to create order", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"创建订单失败: {str(e)}"
        )


@router.get("/{order_id}")
async def get_order(
    order_id: str,
    db: AsyncSession = Depends(get_async_db)
):
    """获取订单详情"""
    try:
        order_service = OrderService(db)
        order = await order_service.get_order(order_id)
        
        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="订单不存在"
            )
        
        return order
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get order", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"获取订单失败: {str(e)}"
        )


@router.get("/")
async def list_orders(
    user_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_async_db)
):
    """获取订单列表"""
    try:
        order_service = OrderService(db)
        result = await order_service.list_orders(
            user_id=user_id or 1,
            status=status,
            page=page,
            size=size
        )
        
        return result
    except Exception as e:
        logger.error("Failed to list orders", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"获取订单列表失败: {str(e)}"
        )


@router.put("/{order_id}/status")
async def update_order_status(
    order_id: str,
    status_data: dict,
    db: AsyncSession = Depends(get_async_db)
):
    """更新订单状态"""
    try:
        order_service = OrderService(db)
        result = await order_service.update_order_status(
            order_id=order_id,
            status=status_data.get("status"),
            operator_id=status_data.get("operator_id")
        )
        
        return result
    except Exception as e:
        logger.error("Failed to update order status", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"更新订单状态失败: {str(e)}"
        )


@router.post("/{order_id}/cancel")
async def cancel_order(
    order_id: str,
    cancel_data: dict,
    db: AsyncSession = Depends(get_async_db)
):
    """取消订单"""
    try:
        order_service = OrderService(db)
        result = await order_service.cancel_order(
            order_id=order_id,
            user_id=cancel_data.get("user_id", 1),
            reason=cancel_data.get("reason")
        )
        
        return result
    except Exception as e:
        logger.error("Failed to cancel order", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"取消订单失败: {str(e)}"
        )

