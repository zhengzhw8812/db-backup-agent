import json
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app import config
from app.db.models import DbConnection
from app.core.crypto import Crypto
from app.adapters.base import ConnectionInfo, get_adapter


def _validate_sqlite_path(db_name: str | None) -> None:
    """SQLite 备份的 db 文件路径必须落在 data_dir 内且避开 keys/sqlite 系统目录,
    杜绝任意文件读/写或覆盖主密钥/应用配置库。"""
    if not db_name:
        return
    root = config.settings.data_dir.resolve()
    target = (root / db_name).resolve() if not Path(db_name).is_absolute() else Path(db_name).resolve()
    if target != root and root not in target.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SQLite 文件路径必须位于数据目录(data_dir)内",
        )
    for protected in (root / "keys", root / "sqlite"):
        if target == protected or protected in target.parents:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="SQLite 文件路径不能位于系统保留目录(keys/sqlite)内",
            )


def _validate_sqlite_paths(db_name: str | None, db_names: list[str] | None) -> None:
    _validate_sqlite_path(db_name)
    for name in db_names or []:
        _validate_sqlite_path(name)


def create_connection(db: Session, crypto: Crypto, data) -> DbConnection:
    if data.type == "sqlite":
        _validate_sqlite_paths(data.db_name, getattr(data, "db_names", None))
    c = DbConnection(
        name=data.name,
        type=data.type,
        host=data.host,
        port=data.port,
        db_name=data.db_name,
        db_names=json.dumps(data.db_names) if data.db_names else None,
        username=data.username,
        password_enc=crypto.encrypt(data.password) if data.password else None,
        extra=json.dumps(data.extra) if data.extra is not None else None,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def get_connection(db: Session, conn_id: int) -> DbConnection:
    c = db.get(DbConnection, conn_id)
    if c is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="连接不存在")
    return c


def list_connections(db: Session) -> list[DbConnection]:
    return db.query(DbConnection).order_by(DbConnection.id).all()


def update_connection(db: Session, crypto: Crypto, conn_id: int, data) -> DbConnection:
    c = get_connection(db, conn_id)
    effective_type = data.type or c.type
    effective_db_name = data.db_name if data.db_name is not None else c.db_name
    if data.db_names is not None:
        effective_db_names = data.db_names
    elif c.db_names:
        try:
            effective_db_names = json.loads(c.db_names)
        except (TypeError, ValueError):
            effective_db_names = []
    else:
        effective_db_names = []
    if effective_type == "sqlite":
        _validate_sqlite_paths(effective_db_name, effective_db_names)
    for field in ("name", "type", "host", "port", "db_name", "username"):
        val = getattr(data, field)
        if val is not None:
            setattr(c, field, val)
    # 仅非空才更新密码;空串视为"不修改",避免前端表单重提交时把密码清空
    if data.password:
        c.password_enc = crypto.encrypt(data.password)
    if data.db_names is not None:
        c.db_names = json.dumps(data.db_names) if data.db_names else None
        if not data.db_names and data.db_name is None:
            c.db_name = None
    if data.extra is not None:
        c.extra = json.dumps(data.extra)
    db.commit()
    db.refresh(c)
    return c


def delete_connection(db: Session, conn_id: int, scheduler=None, backup_dir: Path | None = None) -> None:
    from app.core.fsutil import safe_remove
    from app.db.models import BackupRecord, Schedule
    from app.services.locks import has_running_backup, has_running_restore

    c = get_connection(db, conn_id)
    if has_running_backup(db, conn_id) is not None or has_running_restore(db, conn_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该连接存在运行中的备份或恢复任务,无法删除")

    sched_ids = [s.id for s in db.query(Schedule).filter(Schedule.connection_id == conn_id).all()]
    file_paths = [
        r.file_path
        for r in db.query(BackupRecord).filter(BackupRecord.connection_id == conn_id).all()
        if r.file_path
    ]
    db.delete(c)
    db.commit()

    if scheduler is not None:
        for sid in sched_ids:
            scheduler.remove(sid)
    bdir = (backup_dir or (config.settings.data_dir / "backups")).resolve()
    for fp in file_paths:
        target = (bdir / fp).resolve()
        if bdir in target.parents and target.is_file():
            safe_remove(target)


def decrypt_password(c: DbConnection, crypto: Crypto) -> str | None:
    if not c.password_enc:
        return None
    return crypto.decrypt(c.password_enc)


def test_connection(db: Session, crypto: Crypto, conn_id: int) -> None:
    """探测连接/认证是否可用。失败抛异常(由路由层转 400)。"""
    c = get_connection(db, conn_id)
    info = ConnectionInfo(
        type=c.type, host=c.host, port=c.port, db_name=c.db_name,
        username=c.username, password=decrypt_password(c, crypto),
    )
    get_adapter(c.type).test(info)


def _with_permission(databases: list[str]) -> dict:
    """权限语义:有可备份库 = 有备份权限。空列表提示用户检查授权。"""
    databases = databases or []
    return {"databases": databases, "has_backup_permission": bool(databases)}


def list_databases_for_payload(data) -> dict:
    """保存前:用表单明文凭证列出该账号有备份权限的库(pg/mysql/mongo)。
    redis/sqlite 无列举能力 → 空列表(前端隐藏选择器,整实例/整文件备份)。"""
    adapter = get_adapter(data.type)
    if not hasattr(adapter, "list_databases"):
        return _with_permission([])
    info = ConnectionInfo(
        type=data.type, host=data.host, port=data.port, db_name=data.db_name,
        username=data.username, password=data.password,
    )
    return _with_permission(adapter.list_databases(info))


def list_databases_for_connection(db: Session, crypto: Crypto, conn_id: int) -> dict:
    """保存后:解密已存密码列出该账号有备份权限的库(编辑态、密码未改时用)。
    redis/sqlite 无列举能力 → 空列表(前端隐藏选择器,整实例/整文件备份)。"""
    c = get_connection(db, conn_id)
    adapter = get_adapter(c.type)
    if not hasattr(adapter, "list_databases"):
        return _with_permission([])
    info = ConnectionInfo(
        type=c.type, host=c.host, port=c.port, db_name=c.db_name,
        username=c.username, password=decrypt_password(c, crypto),
    )
    return _with_permission(adapter.list_databases(info))
