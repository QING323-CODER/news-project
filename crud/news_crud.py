from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update
from fastapi.encoders import jsonable_encoder

from db_conf import get_cache, get_json_cache, set_cache
from models.news_model import Category, News
from schemas.base_schema import NewsItemBase



async def get_categories(db: AsyncSession, skip: int = 0, limit: int = 10):
    cache_key = f"news:categories:{skip}:{limit}"
    cached = await get_json_cache(cache_key)
    if cached:
        return cached

    stmt = select(Category).offset(skip).limit(limit)
    result = await db.execute(stmt)
    categories = result.scalars().all()
    if categories:
        payload = jsonable_encoder(categories)
        await set_cache(cache_key, payload, expire=3600)
        return payload
    return []

async def get_news_list(db: AsyncSession, category_id: int, skip: int = 0, limit: int = 10):
    page = skip // limit + 1
    cache_key = f"news:list:{category_id}:{page}:{limit}"
    cached = await get_json_cache(cache_key)
    if cached:
        return cached

    stmt = (
        select(News)
        .where(News.category_id == category_id)
        .order_by(News.publish_time.desc(), News.id.desc())
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(stmt)
    news_list = result.scalars().all()
    if news_list:
        news_data = [
            NewsItemBase.model_validate(item).model_dump(mode="json", by_alias=True)
            for item in news_list
        ]
        await set_cache(cache_key, news_data, expire=300)
        return news_data
    return []

async def get_news_count(db: AsyncSession, category_id: int):
    cache_key = f"news:count:{category_id}"
    cached = await get_cache(cache_key)
    if cached is not None:
        try:
            return int(cached)
        except Exception:
            pass

    stmt = select(func.count(News.id)).where(News.category_id == category_id)
    result = await db.execute(stmt)
    total = result.scalar_one()
    await set_cache(cache_key, int(total), expire=300)
    return total

async def get_news_detail(db: AsyncSession, news_id: int):
    stmt = select(News).where(News.id == news_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()

async def increase_news_views(db: AsyncSession, news_id: int):
    stmt = update(News).where(News.id == news_id).values(views=News.views + 1)
    result = await db.execute(stmt)
    await db.commit()
    return result.rowcount > 0

async def get_related_news(db: AsyncSession, news_id: int, category_id: int, limit: int = 5):
    stmt = (
        select(News)
        .where(News.category_id == category_id, News.id != news_id)
        .order_by(News.views.desc(), News.publish_time.desc(), News.id.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    related_news = result.scalars().all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "content": n.content,
            "image": n.image,
            "author": n.author,
            "publishTime": n.publish_time,
            "categoryId": n.category_id,
            "views": n.views,
        }
        for n in related_news
    ]
