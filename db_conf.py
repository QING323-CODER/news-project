import os
import json
from typing import Any
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession, create_async_engine
import redis.asyncio as redis

# 优先从环境变量读取配置，如果没有则使用默认值
# 在 Docker 环境下，我们通常通过环境变量来配置数据库和 Redis 地址
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "123456")
DB_NAME = os.getenv("DB_NAME", "news_app")

ASYNC_DATABASE_URL = f"mysql+aiomysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_DB = int(os.getenv("REDIS_DB", 0))
redis_client = redis.Redis(
    host=REDIS_HOST,#redis默认主机
    port=REDIS_PORT,#redis默认端口
    db=REDIS_DB,#redis默认数据库
    decode_responses=True#是否对redis返回的结果进行解码
    )
# 字符串缓存
async def get_cache(key: str):
    try:
        return await redis_client.get(key)
    except Exception as e:
        print(f"获取缓存失败: {e}")
        return None
# JSON缓存
async def get_json_cache(key: str):
    try:
        data = await redis_client.get(key)
        if data:
            return json.loads(data)
        return None
    except Exception as e:
        print(f"获取缓存失败: {e}")
        return None
#设置缓存
async def set_cache(key: str, value: Any, expire: int = 3600):
    try:
        if isinstance(value, (dict,list)):
            value = json.dumps(value,ensure_ascii=False)#对json进行编码，防止中文乱码
        await redis_client.set(key, value, expire)
        return True
    except Exception as e:
        print(f"设置缓存失败: {e}")
        return False




async_engine = create_async_engine(
    ASYNC_DATABASE_URL, 
    echo=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine, 
    class_=AsyncSession, 
    expire_on_commit=False
)

async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

async def init_db():
    from models import news_model, users_model, favorite_model, history_model

    async with async_engine.begin() as conn:
        await conn.run_sync(news_model.Base.metadata.create_all)
        await conn.run_sync(users_model.Base.metadata.create_all)
        await conn.run_sync(favorite_model.Base.metadata.create_all)
        await conn.run_sync(history_model.Base.metadata.create_all)

def get_engine():
    from sqlalchemy import create_engine
    SYNC_DATABASE_URL = ASYNC_DATABASE_URL.replace("mysql+aiomysql", "mysql+pymysql")
    return create_engine(SYNC_DATABASE_URL)
