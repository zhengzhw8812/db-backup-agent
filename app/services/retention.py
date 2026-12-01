from __future__ import annotations
from datetime import datetime, timedelta
from pathlib import Path
from sqlalchemy.orm import Session

from app.db.models import DbConnection, BackupRecord, RestoreRecord, Schedule
from app.core.fsutil import safe_remove
from app.core.clock import utcnow


def run_retention(db: Session, crypto, conn: DbConnection, backup_dir: Path) -> int:
    """删除该连接超过最激进 retention_days 的成功备份(文件+记录)。无计划 → 0。"""
    schedules = (
        db.query(Schedule)
        .filter(Schedule.connection_id == conn.id, Schedule.enabled.is_(True))
        .all()
    )
    if not schedules:
        return 0
    # 至少保留 1 天,避免 retention_days=0 把"刚生成的备份"立即删掉
    days = max(min(s.retention_days for s in schedules), 1)
    cutoff = utcnow() - timedelta(days=days)
    old = (
        db.query(BackupRecord)
        .filter(BackupRecord.connection_id == conn.id,
                BackupRecord.status == "success",
                BackupRecord.started_at < cutoff)
        .all()
    )
    base = backup_dir.resolve()
    count = 0
    for rec in old:
        if rec.verify_status == "running":
            continue
        active_restore = (
            db.query(RestoreRecord)
            .filter(RestoreRecord.backup_record_id == rec.id, RestoreRecord.status == "running")
            .first()
        )
        if active_restore is not None:
            continue
        local_path: Path | None = None
        if rec.file_path:
            candidate = (base / rec.file_path).resolve()
            if base not in candidate.parents:
                continue
            # 云联动先行:任一启用目标删除失败 → 本条整体保留(文件+记录),下轮重试
            from app.services.sync_service import delete_cloud_copies

            _, failed = delete_cloud_copies(db, crypto, conn.id, rec.file_path)
            if failed:
                continue
            local_path = candidate
        db.delete(rec)
        db.commit()
        if local_path is not None:
            safe_remove(local_path)
        count += 1
    return count
