from __future__ import annotations
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.models import DbConnection, BackupRecord, RestoreRecord
from app.core.crypto import Crypto
from app.core.archive import decompress_file, sha256_of_file
from app.core.fsutil import safe_remove
from app.adapters.base import get_adapter, BackupCancelled
from app.services.backup_service import _conn_info, log_terminal_state
from app.services.backup_set import restore_set
from app.workers.progress import ProgressReporter
from app.core.clock import utcnow


def _is_set_file(file_path: str | None) -> bool:
    return bool(file_path and ".set." in file_path)


def run_restore(
    db: Session,
    crypto: Crypto,
    backup_record: BackupRecord,
    target_conn: DbConnection,
    reporter: ProgressReporter,
    backup_dir: Path,
    restore_record_id: int,
    now_fn=utcnow,
) -> RestoreRecord:
    """对一条已存在的 running 恢复记录执行:校验 → 解压 → 还原,并写入终态。

    校验阶段比对备份文件 SHA-256 与记录 checksum(完整性护栏,不一致即失败)。
    记录由调用方预先创建,restore_record_id 同时作为进度频道与取消锚点。
    每阶段上报进度,阶段间隙检查取消;失败捕获异常;中间 raw 文件统一在 finally 清理。"""
    restore_record = db.get(RestoreRecord, restore_record_id)
    if restore_record is None:
        raise ValueError(f"恢复记录不存在: {restore_record_id}")
    if restore_record.started_at is None:
        restore_record.started_at = now_fn()
    db.commit()

    raw_path = backup_dir / f"restore_{restore_record_id}.sql"
    start = time.monotonic()

    def _check_cancel():
        if reporter.is_cancelled():
            restore_record.status = "cancelled"
            restore_record.finished_at = now_fn()
            restore_record.duration_ms = int((time.monotonic() - start) * 1000)
            db.commit()
            db.refresh(restore_record)
            reporter.report("cancelled")
            log_terminal_state(db, level="warning", source="restore",
                               message=f"恢复到 {target_conn.name} 已取消")
            return True
        return False

    try:
        source_conn = db.get(DbConnection, backup_record.connection_id)
        if source_conn is not None and source_conn.type != target_conn.type:
            raise ValueError(f"备份源({source_conn.type})与目标连接({target_conn.type})类型不匹配")

        # 备份集(多库打包):整集还原走专用管线(在 try/except 内兜底,防异常卡 running)
        if (backup_record.db_names or "").count(",") >= 1 or _is_set_file(backup_record.file_path):
            return restore_set(db, crypto, target_conn, backup_record,
                               restore_record_id, backup_dir, reporter)

        if _check_cancel():
            return restore_record

        # 1. 完整性校验
        reporter.report("verify")
        if not backup_record.file_path:
            raise FileNotFoundError("备份记录无文件路径")
        backup_path = (backup_dir / backup_record.file_path).resolve()
        base = backup_dir.resolve()
        if backup_path != base and base not in backup_path.parents:
            raise ValueError("备份文件路径非法")
        if not backup_path.exists():
            raise FileNotFoundError("备份文件不存在")
        if not backup_record.checksum:
            raise ValueError("备份记录缺少校验和,无法校验完整性")
        if sha256_of_file(backup_path) != backup_record.checksum:
            raise ValueError("校验和不匹配,备份文件可能损坏")

        if _check_cancel():
            return restore_record

        # 2. 解压
        reporter.report("decompress")
        decompress_file(backup_path, raw_path)

        if _check_cancel():
            return restore_record

        # 3. 还原
        reporter.report("restore")
        adapter = get_adapter(target_conn.type)
        if target_conn.type == "sqlite":
            from app.services.connection_service import _validate_sqlite_path

            restore_db = target_conn.db_name
            _validate_sqlite_path(restore_db)
        else:
            restore_db = target_conn.db_name if target_conn.db_name is not None else backup_record.db_name
        adapter.restore(_conn_info(target_conn, crypto, restore_db), str(raw_path), is_cancelled=reporter.is_cancelled)

        restore_record.status = "success"
        restore_record.finished_at = now_fn()
        restore_record.duration_ms = int((time.monotonic() - start) * 1000)
        db.commit()
        db.refresh(restore_record)
        reporter.report("success")
        return restore_record
    except BackupCancelled:
        restore_record.status = "cancelled"
        restore_record.finished_at = now_fn()
        restore_record.duration_ms = int((time.monotonic() - start) * 1000)
        db.commit()
        db.refresh(restore_record)
        reporter.report("cancelled")
        log_terminal_state(db, level="warning", source="restore",
                           message=f"恢复到 {target_conn.name} 已取消")
        return restore_record
    except Exception as exc:
        restore_record.status = "failed"
        restore_record.error = str(exc)
        restore_record.finished_at = now_fn()
        restore_record.duration_ms = int((time.monotonic() - start) * 1000)
        db.commit()
        db.refresh(restore_record)
        reporter.report("failed", str(exc))
        log_terminal_state(db, level="error", source="restore",
                           message=f"恢复到 {target_conn.name} 失败", context=str(exc))
        return restore_record
    finally:
        safe_remove(raw_path)
