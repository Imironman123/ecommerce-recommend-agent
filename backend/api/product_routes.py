"""商品管理路由"""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from database import get_db
from models import Product, Category
from schemas import SuccessResponse, PaginatedResponse
from auth import get_current_user

router = APIRouter()


@router.get("/")
async def list_products(keyword: str = None, category_id: str = None,
                        min_price: float = None, max_price: float = None,
                        brand: str = None, sort_by: str = "relevance",
                        page: int = 1, page_size: int = 20,
                        user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """商品列表 - 支持关键词/分类/价格/品牌筛选"""
    def apply_filters(q):
        q = q.where(Product.status == "active")
        if keyword: q = q.where(Product.name.ilike(f"%{keyword}%"))
        if category_id: q = q.where(Product.category_id == UUID(category_id))
        if min_price is not None: q = q.where(Product.price >= min_price)
        if max_price is not None: q = q.where(Product.price <= max_price)
        if brand: q = q.where(Product.brand.ilike(f"%{brand}%"))
        return q

    query = apply_filters(select(Product))
    total = (await db.execute(apply_filters(select(func.count(Product.id))))).scalar()
    offset = (page - 1) * page_size
    if sort_by == "price_asc": query = query.order_by(Product.price.asc())
    elif sort_by == "price_desc": query = query.order_by(Product.price.desc())
    elif sort_by == "sales": query = query.order_by(Product.sales_count.desc())
    elif sort_by == "rating": query = query.order_by(Product.rating.desc())
    else: query = query.order_by(Product.sales_count.desc())
    products = (await db.execute(query.offset(offset).limit(page_size))).scalars().all()
    return PaginatedResponse(items=[{"id": str(p.id), "name": p.name, "price": float(p.price),
                                     "original_price": float(p.original_price) if p.original_price else None,
                                     "brand": p.brand, "image_url": p.image_url, "rating": p.rating,
                                     "review_count": p.review_count, "sales_count": p.sales_count,
                                     "stock": p.stock} for p in products],
                             total=total, page=page, page_size=page_size)


@router.get("/categories/list")
async def list_categories(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    cats = (await db.execute(select(Category).order_by(Category.sort_order))).scalars().all()
    return SuccessResponse(data=[{"id": str(c.id), "name": c.name,
                                  "parent_id": str(c.parent_id) if c.parent_id else None,
                                  "icon": c.icon} for c in cats])


@router.get("/{product_id}")
async def get_product(product_id: UUID, user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = (await db.execute(select(Product).where(Product.id == product_id))).scalar_one_or_none()
    if not p: raise HTTPException(404, "Product not found")
    return SuccessResponse(data={"id": str(p.id), "name": p.name, "description": p.description,
                                 "price": float(p.price),
                                 "original_price": float(p.original_price) if p.original_price else None,
                                 "brand": p.brand, "image_url": p.image_url, "attributes": p.attributes,
                                 "stock": p.stock, "rating": p.rating, "review_count": p.review_count,
                                 "sales_count": p.sales_count})
