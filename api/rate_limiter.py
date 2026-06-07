import time
import redis
from fastapi import Request, HTTPException
from core.config import REDIS_URL

class RateLimiter:
    def __init__(self, requests_limit: int, window_seconds: int):
        self.requests_limit = requests_limit
        self.window_seconds = window_seconds
        try:
            self.redis = redis.from_url(REDIS_URL, decode_responses=True)
        except Exception:
            self.redis = None

    async def check(self, request: Request):
        if not self.redis:
            return # Skip if Redis is unavailable
            
        ip = request.client.host if request.client else "unknown"
        key = f"rate_limit:{request.url.path}:{ip}"
        
        try:
            current_count = self.redis.get(key)
            if current_count and int(current_count) >= self.requests_limit:
                raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")
            
            pipe = self.redis.pipeline()
            pipe.incr(key)
            pipe.expire(key, self.window_seconds)
            pipe.execute()
        except redis.RedisError:
            pass # Fail open if Redis has issues
