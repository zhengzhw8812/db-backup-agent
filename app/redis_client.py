from __future__ import annotations
import asyncio
import redis.asyncio as aioredis
from app import config

_async_pool: aioredis.ConnectionPool | None = None
_arq_lock: asyncio.Lock | None = None


def get_async_redis() -> aioredis.Redis:
    global _async_pool
    if _async_pool is None:
        _async_pool = aioredis.ConnectionPool.from_url(config.settings.redis_url)
    return aioredis.Redis(connection_pool=_async_pool)


async def close_async_redis() -> None:
    global _async_pool
    if _async_pool is not None:
        try:
            await _async_pool.disconnect()
        except Exception:
            pass
        _async_pool = None


async def get_arq_pool(app):
    """线程/协程安全惰性创建 arq 连接池(测试里可直接覆盖 app.state.arq)。"""
    global _arq_lock
    if getattr(app.state, "arq", None) is not None:
        return app.state.arq
    if _arq_lock is None:
        _arq_lock = asyncio.Lock()
    async with _arq_lock:
        if getattr(app.state, "arq", None) is None:
            from arq import create_pool
            from arq.connections import RedisSettings

            app.state.arq = await create_pool(RedisSettings.from_dsn(config.settings.redis_url))
    return app.state.arq
