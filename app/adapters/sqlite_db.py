from __future__ import annotations
import os
import shutil
import tempfile
from pathlib import Path
from typing import Callable

from app import config
from app.adapters.base import ConnectionInfo, register_adapter


def _resolve_sqlite_path(db_name: str | None) -> Path:
    if not db_name:
        raise ValueError("SQLite 连接缺少 db_name(文件路径)")
    p = Path(db_name)
    if p.is_absolute():
        return p.resolve()
    root = config.settings.data_dir.resolve()
    target = (root / p).resolve()
    if target != root and root not in target.parents:
        raise ValueError("SQLite 相对路径不能越出数据目录")
    return target


class SqliteAdapter:
    """SQLite 文件级备份:dump=拷贝 db 文件,restore=原子替换回 db 文件。

    info.db_name 即 sqlite 数据库文件路径(相对路径相对 data_dir 解析)。
    路径合法性在 connection_service / backup_service / restore_service 校验(须位于 data_dir 内且避开 keys/sqlite)。"""

    type = "sqlite"

    def dump(self, info: ConnectionInfo, dest_path: str, *,
             is_cancelled: Callable[[], bool] | None = None) -> None:
        src = _resolve_sqlite_path(info.db_name)
        shutil.copyfile(src, dest_path)

    def restore(self, info: ConnectionInfo, src_path: str, *,
                is_cancelled: Callable[[], bool] | None = None) -> None:
        target = _resolve_sqlite_path(info.db_name)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".sqlite-restore-", dir=str(target.parent))
        os.close(fd)
        try:
            shutil.copyfile(src_path, tmp)
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(target) + suffix)
                try:
                    sidecar.unlink()
                except OSError:
                    pass
            os.replace(tmp, target)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def test(self, info: ConnectionInfo, *, is_cancelled: Callable[[], bool] | None = None) -> None:
        """SQLite 探测:确认文件存在(路径合法性已在 service 层校验)。"""
        target = _resolve_sqlite_path(info.db_name)
        if not target.exists():
            raise FileNotFoundError(f"数据库文件不存在: {target}")


register_adapter(SqliteAdapter())
