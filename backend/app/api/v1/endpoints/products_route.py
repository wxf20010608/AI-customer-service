"""
产品管理API
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
import structlog

from app.core.database import get_async_db
from app.services.product_service import ProductService

logger = structlog.get_logger()
router = APIRouter()


@router.get("/{product_id}")
async def get_product(
    product_id: int,
    db: AsyncSession = Depends(get_async_db)
):
    """获取产品详情"""
    try:
        product_service = ProductService(db)
        product = await product_service.get_product(product_id)
        
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="产品不存在"
            )
        
        return product
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get product", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"获取产品失败: {str(e)}"
        )


@router.get("/")
async def list_products(
    category: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    min_price: Optional[float] = Query(None),
    max_price: Optional[float] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_async_db)
):
    """获取产品列表"""
    try:
        product_service = ProductService(db)
        result = await product_service.list_products(
            category=category,
            keyword=keyword,
            min_price=min_price,
            max_price=max_price,
            page=page,
            size=size
        )
        
        return result
    except Exception as e:
        logger.error("Failed to list products", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"获取产品列表失败: {str(e)}"
        )


@router.get("/search/")
async def search_products(
    q: str = Query(..., min_length=1),
    category: Optional[str] = Query(None),
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_async_db)
):
    """搜索产品"""
    try:
        product_service = ProductService(db)
        products = await product_service.search_products(
            query=q,
            category=category,
            limit=limit
        )
        
        return {
            "query": q,
            "results": products,
            "count": len(products)
        }
    except Exception as e:
        logger.error("Failed to search products", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"搜索产品失败: {str(e)}"
        )


@router.get("/recommendations/")
async def get_recommendations(
    user_id: Optional[int] = Query(None),
    product_id: Optional[int] = Query(None),
    limit: int = Query(5, ge=1, le=20),
    db: AsyncSession = Depends(get_async_db)
):
    """获取产品推荐"""
    try:
        product_service = ProductService(db)
        recommendations = await product_service.get_product_recommendations(
            user_id=user_id,
            product_id=product_id,
            limit=limit
        )
        
        return {
            "recommendations": recommendations,
            "count": len(recommendations)
        }
    except Exception as e:
        logger.error("Failed to get recommendations", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"获取推荐失败: {str(e)}"
        )


@router.get("/categories/")
async def get_categories(
    db: AsyncSession = Depends(get_async_db)
):
    """获取产品类别列表"""
    try:
        product_service = ProductService(db)
        categories = await product_service.get_categories()
        
        return {
            "categories": categories,
            "count": len(categories)
        }
    except Exception as e:
        logger.error("Failed to get categories", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"获取类别列表失败: {str(e)}"
        )


@router.get("/{product_id}/stock")
async def check_stock(
    product_id: int,
    quantity: int = Query(1, ge=1),
    db: AsyncSession = Depends(get_async_db)
):
    """检查产品库存"""
    try:
        product_service = ProductService(db)
        stock_info = await product_service.check_stock(
            product_id=product_id,
            quantity=quantity
        )
        
        return stock_info
    except Exception as e:
        logger.error("Failed to check stock", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"检查库存失败: {str(e)}"
        )

