from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from fastapi.responses import JSONResponse
from redis import Redis
from app.core.logging_config import logger
from app.core.settings import settings

redis_client = Redis.from_url(settings.REDIS_URL)

class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            key = f"ratelimit:{request.client.host}"
            request_count = redis_client.incr(key)
            if request_count == 1:
                redis_client.expire(key, 10)
            if request_count > 25:
                logger.warning(f"Rate limit exceeded for {request.client.host}")
                return JSONResponse(
                    status_code=429,
                    content={"error": "Too many requests"}
                )
        except Exception:
            logger.error("Redis unavailable, skipping rate limit")

        return await call_next(request)