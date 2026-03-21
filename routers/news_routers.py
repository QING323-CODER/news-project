from fastapi import APIRouter, Depends
import crud.news_crud as news_crud
from db_conf import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Query
from fastapi.exceptions import HTTPException

router = APIRouter(
    prefix="/api/news",
    tags=["news"]
)

@router.get("/categories")
async def get_categories(skip: int = 0, limit: int = 100, db: AsyncSession = Depends(get_db)):
    categories = await news_crud.get_categories(db, skip=skip, limit=limit)
    return {"code": 200, "msg": "获取分类成功", "data": categories}

@router.get("/list")
async def get_news_list(
    category_id: int = Query(..., alias="categoryId"),
    page: int = 1,
    page_size: int = Query(10, alias="pageSize", le=100),
    include_total: bool = Query(False, alias="includeTotal"),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * page_size
    rows = await news_crud.get_news_list(db, category_id, offset, page_size + 1)
    has_more = len(rows) > page_size
    news_list = rows[:page_size]

    total = None
    if include_total:
        total = await news_crud.get_news_count(db, category_id)

    return {
        "code": 200,
        "msg": "获取新闻列表成功",
        "data": {"list": news_list, "total": total, "hasMore": has_more},
    }

@router.get("/detail")
async def get_news_detail(news_id:int=Query(...,alias="id"),db: AsyncSession = Depends(get_db)):
    news_detail = await news_crud.get_news_detail(db,news_id)
    if not news_detail:
       raise HTTPException(status_code=404, detail="新闻不存在")

    views_increased = await news_crud.increase_news_views(db,news_detail.id)

    if not views_increased:
        raise HTTPException(status_code=500, detail="增加新闻点击量失败")
    
    related_news = await news_crud.get_related_news(db,news_detail.id,news_detail.category_id)
    
    return{
        "code":200,
        "msg":"获取新闻详情成功",
        "data":{
            "id":news_detail.id,
            "title":news_detail.title,
            "content":news_detail.content,
            "image":news_detail.image,
            "author":news_detail.author,
            "publishTime":news_detail.publish_time,
            "categoryId":news_detail.category_id,
            "views":news_detail.views,
            "relatedNews":related_news
        }
    }
