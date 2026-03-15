from fastapi import APIRouter, Query, Depends, status
from models.users_model import User
from utils.auth import get_current_user
from db_conf import  get_db
from utils.response import success_response
from sqlalchemy.ext.asyncio import AsyncSession
from crud import favorite_crud
from schemas.favorite_schema import FavoriteCheckResponse, FavoriteAddRequest, FavoriteListdResponse

router = APIRouter(prefix="/api/favorite", tags=["favorite"])

@router.get("/check")
async def check_favorite(
    news_id: int=Query(..., alias="newsId"),
    user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
    ):
    is_favorite = await favorite_crud.is_news_favorite(db, user.id, news_id)
    return success_response(message="检查新闻是否收藏", data= FavoriteCheckResponse(isFavorite=is_favorite))

@router.post("/add")
async def add_favorite(
    data: FavoriteAddRequest,
    user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
    ):
    result = await favorite_crud.add_news_favorite(db, user.id, data.news_id)
    return success_response(message="收藏新闻成功",data=result)

@router.delete("/remove")
async def remove_favorite(
    news_id: int=Query(..., alias="newsId"),
    user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
    ):
    result = await favorite_crud.remove_news_favorite(db, user.id, news_id)
    if not result:
        return success_response(status_code=status.HTTP_404_NOT_FOUND,message="取消收藏新闻失败")
    return success_response(message="取消收藏新闻成功")

@router.get("/list")
async def get_favorite_list(
    page: int=Query(1,ge=1),
    page_size: int=Query(10, ge=1, le=100, alias="pageSize"),
    user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
    ):
    rows,total_count = await favorite_crud.get_favorite_list(db, user.id, page, page_size)
    favorite_list=[{
        "id": news.id,
        "title": news.title,
        "description": news.description,
        "image": news.image,
        "author": news.author,
        "categoryId": news.category_id,
        "views": news.views,
        "publishTime": news.publish_time,
        "favoriteTime": favorite_time,
        "favoriteId": favorite_id,
    } for news,favorite_time,favorite_id in rows]
    hasmore = total_count > page * page_size
    data = FavoriteListdResponse(
        list=favorite_list,
        has_more=hasmore,
        total=total_count,
    )
    return success_response(message="获取收藏新闻列表成功", data=data)

@router.delete("/clear")
async def clear_favorite(
    user: User=Depends(get_current_user),
    db: AsyncSession=Depends(get_db)
    ):
    result = await favorite_crud.remove_all_favorite(db, user.id)
    return success_response(message=f"清空{result}条收藏新闻列表成功")
