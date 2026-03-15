from fastapi import APIRouter,Depends,Query
from models.users_model import User
from utils.auth import get_current_user
from db_conf import  get_db
from utils.response import success_response
from sqlalchemy.ext.asyncio import AsyncSession
from crud import history_crud
from schemas.history_schema import HistoryAddRequest,HistoryListResponse



router=APIRouter(prefix="/api/history", tags=["history"])

@router.post("/add")
async def add_history(
    data: HistoryAddRequest,
    user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
    ):
    result = await history_crud.add_news_history(db, user.id, data.news_id)
    return success_response(message="添加新闻历史成功",data=result)

@router.get("/list")
async def get_history_list(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100,alias="pageSize"),
    user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
    ):
    rows,total_count = await history_crud.get_history_list(db, user.id, page, page_size)
    history_list=[{
        "id": news.id,
        "title": news.title,
        "description": news.description,
        "image": news.image,
        "author": news.author,
        "categoryId": news.category_id,
        "views": news.views,
        "publishTime": news.publish_time,
        "viewTime": view_time,
        "historyId": history_id,
    } for news, view_time, history_id in rows]
    hasmore = total_count > page * page_size
    data = HistoryListResponse(
        list=history_list,
        has_more=hasmore,
        total=total_count,
    )
    return success_response(message="获取新闻历史成功", data=data)

@router.delete("/delete/{history_id}")
async def clear_history(

    history_id: int,
    user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
    ):
    result = await history_crud.remove_history(db, user.id, history_id)
    if result:
        return success_response(message=f"删除新闻历史成功",data=result)
    else:
        return success_response(message=f"删除新闻历史失败",data=result)

@router.delete("/clear")
async def clear_all_history(
    user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
    ):
    result = await history_crud.clear_all_history(db, user.id)
    if result:
        return success_response(message=f"删除所有新闻历史成功",data=result)
    else:
        return success_response(message=f"删除所有新闻历史失败",data=result)