"""
Kết nối Redis dùng chung cho rate limiter và cost guard.
Không ping Redis lúc import để app vẫn khởi động được khi Redis chưa sẵn sàng.
"""
from typing import Optional
import redis

from app.config import settings

r: Optional[redis.Redis] = (
    redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=1.0,
        socket_timeout=1.0,
    )
    if settings.redis_url
    else None
)


def redis_healthy() -> bool:
    """Kiểm tra kết nối Redis cho endpoint GET /ready."""
    if r is None:
        return False
    try:
        return bool(r.ping())
    except Exception:
        return False


def close_redis() -> None:
    """Đóng kết nối Redis khi graceful shutdown."""
    if r is not None:
        try:
            r.close()
        except Exception:
            pass
