from sqlalchemy.ext.asyncio import AsyncSession
from models.favorite_model import Favorite
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import delete,func
from models.news_model import News
async def is_news_favorite(
    db: AsyncSession, 
    user_id: int,
    news_id: int
    ):
    query = select(Favorite).where(Favorite.user_id == user_id,Favorite.news_id == news_id)
    result = await db.execute(query)
    return result.scalar_one_or_none() is not None

async def add_news_favorite(
    db: AsyncSession, 
    user_id: int,
    news_id: int
    ):
    query = select(Favorite).where(Favorite.user_id == user_id, Favorite.news_id == news_id)
    existing_result = await db.execute(query)
    existing = existing_result.scalar_one_or_none()
    if existing is not None:
        return existing

    favorite = Favorite(user_id=user_id, news_id=news_id)
    db.add(favorite)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing_result = await db.execute(query)
        existing = existing_result.scalar_one_or_none()
        if existing is not None:
            return existing
        raise
    await db.refresh(favorite)
    return favorite

async def remove_news_favorite(
    db: AsyncSession, 
    user_id: int,
    news_id: int
    ):
    query = delete(Favorite).where(Favorite.user_id == user_id, Favorite.news_id == news_id)
    result = await db.execute(query)
    await db.commit()
    return result.rowcount > 0

async def get_favorite_list(
    db: AsyncSession,
    user_id: int,
    page: int=1,
    page_size: int=10
    ):
    count_query = select(func.count()).select_from(Favorite).where(Favorite.user_id == user_id)
    count_result = await db.execute(count_query)
    total_count = count_result.scalar_one()
    query = select(News, Favorite.create_at.label("favorite_time"),Favorite.id.label("favorite_id")).join(Favorite, News.id == Favorite.news_id).where(Favorite.user_id == user_id).order_by(Favorite.create_at.desc()).offset((page-1)*page_size).limit(page_size)
    result = await db.execute(query)
    rows=result.all()
    return rows,total_count

async def remove_all_favorite(
    db: AsyncSession,
    user_id: int
    ):
    query = delete(Favorite).where(Favorite.user_id == user_id)
    result = await db.execute(query)
    await db.commit()
    return result.rowcount or 0