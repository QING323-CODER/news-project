from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select,func
from models.news_model import Category,News
from sqlalchemy import update
from cache.news_cache import set_cache_categories,get_cache_categories,set_cache_news_list,get_cache_news_list
from fastapi.encoders import jsonable_encoder
from schemas.base_schema import NewsItemBase



async def get_categories(db: AsyncSession,skip:int=0,limit:int=10):
    #从缓存中获取新闻分类
    cached_categories = await get_cache_categories()
    if cached_categories:
        return cached_categories
    stmt=select(Category).offset(skip).limit(limit)
    result = await db.execute(stmt)
    categories = result.scalars().all()
    #将新闻分类写入缓存
    if categories:
        categories=jsonable_encoder(categories)
        await set_cache_categories(categories)
    return categories

async def get_news_list(db: AsyncSession,category_id:int,skip:int=0,limit:int=10):
    #从缓存中获取新闻列表
    page=skip//limit +1
    cached_news_list = await get_cache_news_list(category_id,page,limit)
    if cached_news_list:
        # 缓存里已经是按前端需要的字段结构（由 NewsItemBase 序列化得到）
        return cached_news_list
    stmt=select(News).where(News.category_id==category_id).offset(skip).limit(limit)
    result = await db.execute(stmt)
    news_list = result.scalars().all()
    #将新闻列表写入缓存
    if news_list:
        news_data=[NewsItemBase.model_validate(item).model_dump(mode="json",by_alias=True) for item in news_list]
        await set_cache_news_list(category_id,page,limit,news_data)
        return news_data
    return []

async def get_news_count(db: AsyncSession,category_id:int):
    stmt=select(func.count(News.id)).where(News.category_id==category_id)
    result = await db.execute(stmt)
    return result.scalar_one()

async def get_news_detail(db: AsyncSession,news_id:int):
    stmt=select(News).where(News.id==news_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()

async def increase_news_views(db: AsyncSession,news_id:int):
    stmt = update(News).where(News.id==news_id).values(views=News.views+1)
    result = await db.execute(stmt)
    await db.commit()
    return result.rowcount > 0

async def get_related_news(db: AsyncSession,news_id:int,category_id:int,limit:int=5):
    stmt=select(News).where(News.category_id==category_id,News.id!=news_id).order_by(News.views.desc(),News.publish_time.desc()).limit(limit)
    result = await db.execute(stmt)
    #return result.scalars().all()
    related_news = result.scalars().all()
    return [{"id":news_detail.id,
            "title":news_detail.title,
            "content":news_detail.content,
            "image":news_detail.image,
            "author":news_detail.author,
            "publishTime":news_detail.publish_time,
            "categoryId":news_detail.category_id,
            "views":news_detail.views,
    }
        for news_detail in related_news]
