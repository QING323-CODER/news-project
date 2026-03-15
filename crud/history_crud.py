from models.history_model import History
from models.news_model import News
from sqlalchemy import select, func, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession


async def add_news_history(db: AsyncSession, user_id: int, news_id: int):
    query = select(History).where(History.user_id == user_id, History.news_id == news_id)
    existing_result = await db.execute(query)
    existing = existing_result.scalar_one_or_none()
    if existing is not None:
        return existing
    history = History(user_id=user_id, news_id=news_id)
    db.add(history)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing_result = await db.execute(query)
        existing = existing_result.scalar_one_or_none()
        if existing is not None:
            return existing
        raise
    await db.refresh(history)
    return history

async def get_history_list(
    db: AsyncSession,
    user_id: int,
    page: int = 1,
    page_size: int = 10,
    ):
    count_query = select(func.count()).select_from(History).where(History.user_id == user_id)
    count_result = await db.execute(count_query)
    total_count = count_result.scalar_one()
    query = select(News, History.view_time.label("view_time"),History.id.label("history_id")).join(History, News.id == History.news_id).where(History.user_id == user_id).order_by(History.view_time.desc()).offset((page-1)*page_size).limit(page_size)
    result = await db.execute(query)
    rows=result.all()
    return rows,total_count

async def remove_history(db: AsyncSession, user_id: int, history_id: int):
    query = delete(History).where(History.user_id == user_id, History.id == history_id)
    result = await db.execute(query)
    await db.commit()
    return result.rowcount > 0

async def clear_all_history(db: AsyncSession, user_id: int):
    query = delete(History).where(History.user_id == user_id)
    result = await db.execute(query)
    await db.commit()
    return result.rowcount > 0
