from typing import Literal, Optional
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class AIChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=50)
    top_k: int = Field(default=6, ge=1, le=20)


class AISource(BaseModel):
    id: int
    title: str
    publish_time: Optional[str] = Field(default=None, alias="publishTime")
    author: Optional[str] = None


class AIChatResponse(BaseModel):
    answer: str
    sources: list[AISource]
    cached: bool = False


class AIIndexRequest(BaseModel):
    limit: int = Field(default=200, ge=1, le=2000)
    category_id: Optional[int] = Field(default=None, alias="categoryId")
    recreate: bool = False
    chunk_size: int = Field(default=800, ge=200, le=2000)
    chunk_overlap: int = Field(default=120, ge=0, le=600)


class AIIndexResponse(BaseModel):
    milvus_enabled: bool
    news_count: int
    chunk_count: int


class AISummaryResponse(BaseModel):
    summary: str
    key_points: list[str] = Field(alias="keyPoints")
    keywords: list[str]
    cached: bool = False
