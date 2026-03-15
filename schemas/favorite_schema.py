from pydantic import BaseModel, Field
from schemas.base_schema import NewsItemBase
from datetime import datetime
from pydantic.config import ConfigDict
class FavoriteCheckResponse(BaseModel):
    is_favorite:bool = Field(...,alias="isFavorite")

class FavoriteAddRequest(BaseModel):
    news_id:int = Field(...,alias="newsId")

class FavoriteNewsItemResponse(NewsItemBase):
    favorite_id:int = Field(...,alias="favoriteId")
    favorite_time:datetime = Field(...,alias="favoriteTime")
    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True,
    )

class FavoriteListdResponse(BaseModel):
    list:list[FavoriteNewsItemResponse]
    has_more:bool = Field(alias="hasMore")
    total:int

    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True,
    )
