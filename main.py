import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))

from utils.exception_handers import register_exception_handlers

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import news_routers, users_routers, favorite_routers, history_routers
from db_conf import init_db, redis_client as get_redis
from utils.response import success_response
import anyio
import uvicorn

app = FastAPI()

register_exception_handlers(app)

app.include_router(news_routers.router)
app.include_router(users_routers.router)
app.include_router(favorite_routers.router)
app.include_router(history_routers.router)

@app.on_event("startup")
async def startup():
    await init_db()

origins = [
    "http://localhost",
    "http://localhost:8000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():    
    return {"message": "Hello World"}

@app.get("/api/redis/ping")
async def redis_ping():
    r = get_redis()
    ok = await r.ping()
    return success_response(message="PONG" if ok else "Redis未响应", data={"ok": bool(ok)})

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
