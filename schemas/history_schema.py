from pydantic import BaseModel, Field
from pydantic.config import ConfigDict

class HistoryAddRequest(BaseModel):
    news_id:int = Field(alias="newsId")

class HistoryListResponse(BaseModel):
    list:list[dict]
    has_more:bool = Field(alias="hasMore")
    total:int
    model_config = ConfigDict(
        populate_by_name=True,
        from_attributes=True,
    )