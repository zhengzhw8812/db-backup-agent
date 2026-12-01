"""多库备份集(Backup Set):勾选多库 → 单一归档文件 → 整集还原。

- pg:每库 pg_dump 纯 SQL + manifest.json → tar.gz(还原逐库 CREATE DATABASE + psql)
- mysql:mysqldump --databases(原生自带 CREATE DATABASE)→ gzip
- mongo:mongodump --archive --gzip --nsList(原生多库)
部分库失败 → RestoreRecord.status="partial",error 记明细,其余库继续。
密码不入 argv:pg 走 PGPASSWORD env,mysql 走 defaults-extra-file。"""
from __future__ import annotations
import gzip
import json
import os
import shutil
import tarfile
import time
from pathlib import Path
from typing import Callable

from sqlalchemy.orm import Session

from app.adapters.base import (
    BackupCancelled,
    ConnectionInfo,
    DEFAULT_TIMEOUT,
    get_adapter,
    run_subprocess,
    run_subprocess_capture,
)
from app.core.archive import sha256_of_file
from app.core.clock import utcnow
from app.core.crypto import Crypto
from app.db.models import BackupRecord, DbConnection, RestoreRecord


def _psql_capture(argv: list[str], env: dict | None = None, *,
                  is_cancelled: Callable[[], bool] | None = None) -> str:
    from app.adapters.postgres import run_subprocess_capture

    return run_subprocess_capture(argv, env=env, timeout=30, is_cancelled=is_cancelled)


def _psql_ok(argv: list[str], env: dict | None = None, *,
             timeout: int | None = DEFAULT_TIMEOUT,
             is_cancelled: Callable[[], bool] | None = None) -> bool:
    """跑一条 psql 命令,退出码 0 = True。(测试可替换)"""
    from app.adapters.postgres import run_subprocess

    try:
        run_subprocess(argv, env=env, timeout=timeout, is_cancelled=is_cancelled)
        return True
    except BackupCancelled:
        raise
    except Exception:
        return False


def _validate_db_name(dbn: str) -> str:
    if not dbn or "/" in dbn or "\\" in dbn or ".." in dbn or "\x00" in dbn:
        raise ValueError(f"非法数据库名: {dbn!r}")
    return dbn


def _validate_set_file(backup_dir: Path, record: BackupRecord) -> Path:
    if not record.file_path:
        raise FileNotFoundError("备份记录无文件路径")
    base = backup_dir.resolve()
    set_file = (base / record.file_path).resolve()
    if base not in set_file.parents or not set_file.is_file():
        raise ValueError("备份文件路径非法或不存在")
    if not record.checksum:
        raise ValueError("备份记录缺少校验和,无法校验完整性")
    if sha256_of_file(set_file) != record.checksum:
        raise ValueError("校验和不匹配,备份文件可能损坏")
    return set_file


def _pg_argv(info: ConnectionInfo, dbname: str, extra: list[str]) -> list[str]:
    from app.adapters.postgres import PostgresAdapter

    return PostgresAdapter().base_argv(info, dbname) + list(extra)


def _info_with_password(conn: DbConnection, crypto: Crypto, db_name: str | None) -> ConnectionInfo:
    from app.services.connection_service import decrypt_password

    return ConnectionInfo(
        type=conn.type, host=conn.host, port=conn.port,
        db_name=db_name, username=conn.username,
        password=decrypt_password(conn, crypto),
    )


def _info_with(info: ConnectionInfo, db_name: str | None) -> ConnectionInfo:
    return ConnectionInfo(
        type=info.type, host=info.host, port=info.port,
        db_name=db_name, username=info.username, password=info.password,
    )


def dump_set_pg(info: ConnectionInfo, db_names: list[str], set_dir: Path,
                final_name: str = "set.tar.gz", *,
                is_cancelled: Callable[[], bool] | None = None) -> Path:
    """逐库 pg_dump → manifest.json → tar.gz。返回归档路径。"""
    set_dir.mkdir(parents=True, exist_ok=True)
    adapter = get_adapter("pg")
    for dbn in db_names:
        _validate_db_name(dbn)
        if is_cancelled is not None and is_cancelled():
            raise BackupCancelled()
        per_db = set_dir / f"{dbn}.sql"
        adapter.dump(_info_with(info, dbn), str(per_db), is_cancelled=is_cancelled)
    manifest = {"databases": db_names, "created_at": utcnow().isoformat()}
    (set_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False))

    out = set_dir.parent / final_name
    with tarfile.open(out, "w:gz") as tf:
        for f in sorted(set_dir.iterdir()):
            tf.add(f, arcname=f.name)
    return out


def dump_set_mysql(info: ConnectionInfo, db_names: list[str], set_dir: Path,
                   final_name: str = "set.sql.gz", *,
                   is_cancelled: Callable[[], bool] | None = None) -> Path:
    """mysqldump --databases(流式写临时 SQL 再 gzip,避免管道死锁)。"""
    out = set_dir.parent / final_name
    return get_adapter("mysql").dump_set(info, db_names, out, is_cancelled=is_cancelled)


def dump_set_mongo(info: ConnectionInfo, db_names: list[str], set_dir: Path,
                   final_name: str = "set.archive.gz", *,
                   is_cancelled: Callable[[], bool] | None = None) -> Path:
    """逐库 mongodump --db --archive --gzip + manifest.json → tar.gz。"""
    out = set_dir.parent / final_name
    return get_adapter("mongo").dump_set(info, db_names, out, is_cancelled=is_cancelled)


def dump_set(info: ConnectionInfo, db_names: list[str], set_dir: Path,
             final_name: str, *,
             is_cancelled: Callable[[], bool] | None = None) -> Path:
    """按类型分派备份集打包。返回最终归档文件路径。"""
    set_dir.mkdir(parents=True, exist_ok=True)
    if info.type == "pg":
        return dump_set_pg(info, db_names, set_dir, final_name, is_cancelled=is_cancelled)
    if info.type == "mysql":
        return dump_set_mysql(info, db_names, set_dir, final_name, is_cancelled=is_cancelled)
    if info.type == "mongo":
        return dump_set_mongo(info, db_names, set_dir, final_name, is_cancelled=is_cancelled)
    raise ValueError(f"类型 {info.type} 不支持备份集")


def _log_restore_terminal(db: Session, conn, rr: RestoreRecord) -> None:
    """备份集恢复终态写系统日志:failed=error,partial=warning。"""
    from app.services.backup_service import log_terminal_state

    if rr.status == "failed":
        log_terminal_state(db, level="error", source="restore",
                           message=f"恢复到 {conn.name}(备份集) 失败", context=rr.error)
    elif rr.status == "partial":
        log_terminal_state(db, level="warning", source="restore",
                           message=f"恢复到 {conn.name}(备份集) 部分库失败", context=rr.error)


def restore_set_pg(db: Session, crypto: Crypto, conn,
                   set_file: Path, restore_record_id: int, backup_dir: Path,
                   reporter=None) -> RestoreRecord:
    """pg 备份集整集还原:解包 → 缺库 CREATE → 逐库 psql(ON_ERROR_STOP=1) → partial 语义。"""
    from app.adapters.postgres import PostgresAdapter
    from app.services.backup_service import log_terminal_state

    start = time.monotonic()
    rr = db.get(RestoreRecord, restore_record_id)
    work = backup_dir / f".restore-set-{restore_record_id}"
    work.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    restored: list[str] = []

    def _report(stage: str, detail: str = "") -> None:
        if reporter is not None:
            reporter.report(stage, detail)

    def _is_cancelled() -> bool:
        return reporter is not None and reporter.is_cancelled()

    try:
        if _is_cancelled():
            raise BackupCancelled()
        _report("decompress")
        with tarfile.open(set_file) as tf:
            tf.extractall(work, filter="data")
        manifest = json.loads((work / "manifest.json").read_text())
        dbs: list[str] = manifest["databases"]

        for i, dbn in enumerate(dbs, 1):
            if _is_cancelled():
                raise BackupCancelled()
            _validate_db_name(dbn)
            _report("restore", f"{dbn} ({i}/{len(dbs)})")
            try:
                info = _info_with_password(conn, crypto, dbn)
                env = PostgresAdapter().env(info)
                dbn_sql = dbn.replace("'", "''")
                dbn_ident = dbn.replace('"', '""')
                # 库存在性按"结果内容"判断(psql 无行时退出码仍为 0,不能看 rc)
                exists = _psql_capture(
                    _pg_argv(info, "postgres",
                             ["-tAc", f"SELECT 1 FROM pg_database WHERE datname='{dbn_sql}'"]),
                    env=env,
                ).strip() == "1"
                if not exists:
                    if not _psql_ok(_pg_argv(info, "postgres",
                                             ["-c", f'CREATE DATABASE "{dbn_ident}"']), env):
                        errors.append(f"{dbn}: CREATE DATABASE 失败")
                        continue
                sql_file = (work / f"{dbn}.sql").resolve()
                if work.resolve() not in sql_file.parents:
                    raise ValueError(f"非法备份集成员路径: {dbn}")
                if _psql_ok(_pg_argv(info, dbn, ["-v", "ON_ERROR_STOP=1", "-f", str(sql_file)]), env):
                    restored.append(dbn)
                else:
                    errors.append(f"{dbn}: psql 非零退出")
            except BackupCancelled:
                raise
            except Exception as exc:
                errors.append(f"{dbn}: {exc}")

        rr = db.get(RestoreRecord, restore_record_id)
        if not errors:
            rr.status = "success"; rr.error = None
        elif restored:
            rr.status = "partial"; rr.error = "部分库还原失败:" + "; ".join(errors)
        else:
            rr.status = "failed"; rr.error = "全部库还原失败:" + "; ".join(errors)
        rr.finished_at = utcnow()
        rr.duration_ms = int((time.monotonic() - start) * 1000)
        db.commit(); db.refresh(rr)
        _report(rr.status, rr.error or "")
        _log_restore_terminal(db, conn, rr)
        return rr
    except BackupCancelled:
        rr = db.get(RestoreRecord, restore_record_id)
        rr.status = "cancelled"
        rr.finished_at = utcnow()
        rr.duration_ms = int((time.monotonic() - start) * 1000)
        db.commit(); db.refresh(rr)
        _report("cancelled")
        log_terminal_state(db, level="warning", source="restore",
                           message=f"恢复到 {conn.name}(备份集) 已取消")
        return rr
    finally:
        shutil.rmtree(work, ignore_errors=True)


def restore_set_mysql(db: Session, crypto: Crypto, conn,
                      set_file: Path, restore_record_id: int, backup_dir: Path,
                      reporter=None) -> RestoreRecord:
    """mysql 备份集:解压 → mysql < dump(原生 CREATE DATABASE 自动落库)。"""
    from app.services.backup_service import log_terminal_state

    start = time.monotonic()
    rr = db.get(RestoreRecord, restore_record_id)
    work = backup_dir / f".restore-set-{restore_record_id}"
    work.mkdir(parents=True, exist_ok=True)
    is_cancelled = reporter.is_cancelled if reporter is not None else None
    try:
        if is_cancelled and is_cancelled():
            raise BackupCancelled()
        if reporter is not None:
            reporter.report("decompress")
        info = _info_with_password(conn, crypto, None)
        raw = work / "set.sql"
        with gzip.open(set_file) as fin, open(raw, "wb") as fout:
            shutil.copyfileobj(fin, fout)
        if is_cancelled and is_cancelled():
            raise BackupCancelled()
        if reporter is not None:
            reporter.report("restore")
        adapter = get_adapter("mysql")
        adapter.restore(info, str(raw), is_cancelled=is_cancelled)
        rr.status = "success"; rr.error = None
    except BackupCancelled:
        rr.status = "cancelled"; rr.error = None
        rr.finished_at = utcnow()
        rr.duration_ms = int((time.monotonic() - start) * 1000)
        db.commit(); db.refresh(rr)
        if reporter is not None:
            reporter.report("cancelled")
        log_terminal_state(db, level="warning", source="restore",
                           message=f"恢复到 {conn.name}(备份集) 已取消")
        return rr
    except Exception as exc:
        rr.status = "failed"; rr.error = str(exc)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    rr.finished_at = utcnow()
    rr.duration_ms = int((time.monotonic() - start) * 1000)
    db.commit(); db.refresh(rr)
    if reporter is not None:
        reporter.report(rr.status, rr.error or "")
    _log_restore_terminal(db, conn, rr)
    return rr


def restore_set_mongo(db: Session, crypto: Crypto, conn,
                      set_file: Path, restore_record_id: int, backup_dir: Path,
                      reporter=None) -> RestoreRecord:
    """mongo 备份集:支持逐库 tar.gz(manifest + <db>.archive.gz)与兼容单归档 .archive.gz。"""
    from app.services.backup_service import log_terminal_state

    start = time.monotonic()
    rr = db.get(RestoreRecord, restore_record_id)
    work = backup_dir / f".restore-set-{restore_record_id}"
    is_cancelled = reporter.is_cancelled if reporter is not None else None
    try:
        if is_cancelled and is_cancelled():
            raise BackupCancelled()
        adapter = get_adapter("mongo")
        if tarfile.is_tarfile(set_file):
            work.mkdir(parents=True, exist_ok=True)
            if reporter is not None:
                reporter.report("decompress")
            with tarfile.open(set_file) as tf:
                tf.extractall(work, filter="data")
            manifest = json.loads((work / "manifest.json").read_text())
            dbs: list[str] = manifest["databases"]
            errors: list[str] = []
            restored: list[str] = []
            for i, dbn in enumerate(dbs, 1):
                if is_cancelled and is_cancelled():
                    raise BackupCancelled()
                _validate_db_name(dbn)
                if reporter is not None:
                    reporter.report("restore", f"{dbn} ({i}/{len(dbs)})")
                arc = (work / f"{dbn}.archive.gz").resolve()
                if work.resolve() not in arc.parents or not arc.is_file():
                    errors.append(f"{dbn}: 归档成员缺失")
                    continue
                try:
                    info = _info_with_password(conn, crypto, dbn)
                    adapter.restore(info, str(arc), is_cancelled=is_cancelled, gzip_input=True)
                    restored.append(dbn)
                except BackupCancelled:
                    raise
                except Exception as exc:
                    errors.append(f"{dbn}: {exc}")
            if not errors:
                rr.status = "success"; rr.error = None
            elif restored:
                rr.status = "partial"; rr.error = "部分库还原失败:" + "; ".join(errors)
            else:
                rr.status = "failed"; rr.error = "全部库还原失败:" + "; ".join(errors)
        else:
            if reporter is not None:
                reporter.report("restore")
            info = _info_with_password(conn, crypto, None)
            adapter.restore(info, str(set_file), is_cancelled=is_cancelled, gzip_input=True)
            rr.status = "success"; rr.error = None
    except BackupCancelled:
        rr.status = "cancelled"; rr.error = None
        rr.finished_at = utcnow()
        rr.duration_ms = int((time.monotonic() - start) * 1000)
        db.commit(); db.refresh(rr)
        if reporter is not None:
            reporter.report("cancelled")
        log_terminal_state(db, level="warning", source="restore",
                           message=f"恢复到 {conn.name}(备份集) 已取消")
        return rr
    except Exception as exc:
        rr.status = "failed"; rr.error = str(exc)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    rr.finished_at = utcnow()
    rr.duration_ms = int((time.monotonic() - start) * 1000)
    db.commit(); db.refresh(rr)
    if reporter is not None:
        reporter.report(rr.status, rr.error or "")
    _log_restore_terminal(db, conn, rr)
    return rr


def restore_set(db: Session, crypto: Crypto, conn,
                record: BackupRecord, restore_record_id: int, backup_dir: Path,
                reporter=None) -> RestoreRecord:
    """按文件后缀分派整集还原(先校验路径与 SHA-256 完整性)。"""
    if reporter is not None:
        reporter.report("verify")
    set_file = _validate_set_file(backup_dir, record)
    fp = record.file_path or ""
    if fp.endswith(".set.tar.gz"):
        return restore_set_pg(db, crypto, conn, set_file, restore_record_id, backup_dir, reporter)
    if fp.endswith(".set.sql.gz"):
        return restore_set_mysql(db, crypto, conn, set_file, restore_record_id, backup_dir, reporter)
    if fp.endswith(".set.archive.gz"):
        return restore_set_mongo(db, crypto, conn, set_file, restore_record_id, backup_dir, reporter)
    raise ValueError(f"未知备份集格式: {fp}")
