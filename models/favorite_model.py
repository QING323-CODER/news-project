from datetime import datetime
from sqlalchemy import UniqueConstraint, Integer, DateTime, ForeignKey,Index
from sqlalchemy.orm import Mapped, mapped_column
from models.base import Base

class Favorite(Base):
    __tablename__ = "favorite"

    __table_args__ = (
        UniqueConstraint("user_id", "news_id", name="user_news_unique"),
        Index("fk_favorite_user_id", "user_id"),
        Index("fk_favorite_news_id", "news_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True,comment="收藏ID")
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("user.id"),nullable=False,comment="用户ID")
    news_id: Mapped[int] = mapped_column(Integer, ForeignKey("news.id"),nullable=False,comment="新闻ID")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now,nullable=False,comment="创建时间")
    def __repr__(self):
        return f"Favorite(id={self.id}, user_id={self.user_id}, news_id={self.news_id}, created_at={self.created_at})"
