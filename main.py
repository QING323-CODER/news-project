import sys
import os
import time
from pathlib import Path
from typing import Any, Optional

sys.path.append(str(Path(__file__).resolve().parent))

from utils.exception_handers import register_exception_handlers

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from routers import news_routers, users_routers, favorite_routers, history_routers, ai_routers
from db_conf import init_db, redis_client as get_redis
from utils.response import success_response
import anyio
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response
import uvicorn

app = FastAPI()

register_exception_handlers(app)

app.include_router(news_routers.router)
app.include_router(users_routers.router)
app.include_router(favorite_routers.router)
app.include_router(history_routers.router)
app.include_router(ai_routers.router)

class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: Any,
        redis: Any,
        enabled: bool = True,
        default_limit: int = 120,
        default_window_seconds: int = 60,
        auth_limit: int = 10,
        auth_window_seconds: int = 60,
        ai_limit: int = 30,
        ai_window_seconds: int = 60,
    ):
        super().__init__(app)
        self.redis = redis
        self.enabled = enabled
        self.default_limit = default_limit
        self.default_window_seconds = default_window_seconds
        self.auth_limit = auth_limit
        self.auth_window_seconds = auth_window_seconds
        self.ai_limit = ai_limit
        self.ai_window_seconds = ai_window_seconds
        self._memory: dict[str, tuple[int, int]] = {}
        self._memory_lock = anyio.Lock()

    def _get_client_id(self, request: Request) -> str:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
        if request.client and request.client.host:
            return request.client.host
        return "unknown"

    def _match_rule(self, request: Request) -> tuple[str, int, int]:
        path = request.url.path
        if path in {"/openapi.json"} or path.startswith("/docs") or path.startswith("/redoc"):
            return ("skip", 0, 0)
        if request.method.upper() == "OPTIONS":
            return ("skip", 0, 0)
        if path.startswith("/api/user/login") or path.startswith("/api/user/register"):
            return ("auth", self.auth_limit, self.auth_window_seconds)
        if path.startswith("/api/ai/chat"):
            return ("ai", self.ai_limit, self.ai_window_seconds)
        return ("default", self.default_limit, self.default_window_seconds)

    async def _hit_redis(self, key: str, window_seconds: int) -> Optional[int]:
        try:
            pipe = self.redis.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_seconds)
            result = await pipe.execute()
            return int(result[0])
        except Exception:
            return None

    async def _hit_memory(self, key: str, now: int, reset_ts: int) -> int:
        async with self._memory_lock:
            count, existing_reset_ts = self._memory.get(key, (0, reset_ts))
            if now >= existing_reset_ts:
                self._memory[key] = (1, reset_ts)
                return 1
            new_count = count + 1
            self._memory[key] = (new_count, existing_reset_ts)
            return new_count

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not self.enabled:
            return await call_next(request)

        scope, limit, window_seconds = self._match_rule(request)
        if scope == "skip":
            return await call_next(request)

        now = int(time.time())
        bucket_start = now - (now % window_seconds)
        reset_ts = bucket_start + window_seconds
        client_id = self._get_client_id(request)
        key = f"rl:{scope}:{client_id}:{bucket_start}"

        count = await self._hit_redis(key, window_seconds)
        if count is None:
            count = await self._hit_memory(key, now, reset_ts)

        remaining = max(0, limit - count)
        headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Reset": str(reset_ts),
        }

        if count > limit:
            retry_after = max(0, reset_ts - now)
            headers["Retry-After"] = str(retry_after)
            return JSONResponse(
                status_code=429,
                content={
                    "code": 429,
                    "message": "请求过于频繁",
                    "data": {
                        "scope": scope,
                        "limit": limit,
                        "windowSeconds": window_seconds,
                        "retryAfter": retry_after,
                    },
                },
                headers=headers,
            )

        response = await call_next(request)
        for k, v in headers.items():
            response.headers.setdefault(k, v)
        return response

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
    RateLimitMiddleware,
    redis=get_redis,
    enabled=os.getenv("RL_ENABLED", "1") not in {"0", "false", "False"},
    default_limit=int(os.getenv("RL_DEFAULT_LIMIT", "120")),
    default_window_seconds=int(os.getenv("RL_DEFAULT_WINDOW_SECONDS", "60")),
    auth_limit=int(os.getenv("RL_AUTH_LIMIT", "10")),
    auth_window_seconds=int(os.getenv("RL_AUTH_WINDOW_SECONDS", "60")),
    ai_limit=int(os.getenv("RL_AI_LIMIT", "30")),
    ai_window_seconds=int(os.getenv("RL_AI_WINDOW_SECONDS", "60")),
)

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
