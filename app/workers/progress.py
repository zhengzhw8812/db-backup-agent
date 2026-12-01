from __future__ import annotations
import json
import threading
import redis

from app import config

_sync_pools: dict[str, redis.ConnectionPool] = {}
_pool_lock = threading.Lock()


def _get_sync_redis() -> redis.Redis:
    url = config.settings.redis_url
    with _pool_lock:
        pool = _sync_pools.get(url)
        if pool is None:
            pool = redis.ConnectionPool.from_url(url)
            _sync_pools[url] = pool
    return redis.Redis(connection_pool=pool)


def _channel(record_id: int, kind: str = "job") -> str:
    return f"{kind}:{record_id}"


def _cancel_key(record_id: int, kind: str = "job") -> str:
    return f"{kind}:cancel:{record_id}"


class ProgressReporter:
    """向 Redis pub/sub 上报进度;同时提供取消检查。

    kind 区分备份(job)/恢复(restore)频道 —— 两张记录表 id 各自递增,
    不加命名空间会撞车(backup id=5 与 restore id=5 共用 job:5)。"""

    def __init__(self, record_id: int, client: redis.Redis | None = None, kind: str = "job"):
        self.record_id = record_id
        self.kind = kind
        self._client = client or _get_sync_redis()
        self._cancelled = False

    def report(self, stage: str, detail: str = "") -> None:
        # 进度上报是"尽力而为":Redis 瞬时不可用不应让正在执行的备份失败
        try:
            self._client.publish(
                _channel(self.record_id, self.kind),
                json.dumps({"stage": stage, "detail": detail}),
            )
        except Exception:
            pass

    def is_cancelled(self) -> bool:
        # Redis 不可达时假定"不可取消",而不是抛异常让备份失败
        if self._cancelled:
            return True
        try:
            key = _cancel_key(self.record_id, self.kind)
            if self._client.exists(key):
                self._cancelled = True
                try:
                    self._client.delete(key)
                except Exception:
                    pass
                return True
            return False
        except Exception:
            return False


def request_cancel(record_id: int, client: redis.Redis | None = None, kind: str = "job") -> None:
    c = client or _get_sync_redis()
    key = _cancel_key(record_id, kind)
    try:
        c.set(key, "1", ex=86400)
    except TypeError:
        c.set(key, "1")
