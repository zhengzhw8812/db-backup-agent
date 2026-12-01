from __future__ import annotations
import asyncio
import json

from app.bootstrap import bootstrap_keys
from app.core.crypto import Crypto
from app.db.models import DbConnection, BackupRecord, RestoreRecord, SystemLog
from app.db import session as _session
from app.core.clock import utcnow
from app.services.backup_service import run_backup
from app.services.restore_service import run_restore
from app.services.sync_service import run_sync
from app.services.verify_service import run_verify
from app.services.retention import run_retention
from app.services.notifications import notify_backup_result
from app.workers.progress import ProgressReporter


def _run_backup_sync(ctx, connection_id: int, record_ids: list[int]) -> dict:
    _, fernet_key = bootstrap_keys()
    crypto = Crypto(fernet_key.encode("ascii"))
    db = _session._SessionLocal()
    results = []
    try:
        conn = db.get(DbConnection, connection_id)
        if conn is None:
            raise ValueError(f"连接不存在: {connection_id}")
        any_success = False
        for rid in record_ids:
            reporter = ProgressReporter(rid)
            rec = run_backup(db, crypto, conn, reporter, ctx["backup_dir"], rid)
            if rec.status == "success":
                any_success = True
            try:
                notify_backup_result(db, crypto, conn, rec)
            except Exception:
                pass  # 通知失败不影响备份结果
            if rec.status == "success":
                try:
                    sync_res = run_sync(db, crypto, rec, ctx["backup_dir"])
                    if sync_res["synced"] or sync_res["errors"]:
                        lvl = (
                            "error"
                            if sync_res["errors"] and not sync_res["synced"]
                            else ("warning" if sync_res["errors"] else "info")
                        )
                        db.add(SystemLog(
                            level=lvl,
                            source="sync",
                            message=f"自动同步备份 #{rec.id}:{len(sync_res['synced'])} 成功,{len(sync_res['errors'])} 失败",
                            context=json.dumps(sync_res, ensure_ascii=False),
                        ))
                        db.commit()
                except Exception as exc:
                    try:
                        db.rollback()
                        db.add(SystemLog(
                            level="error",
                            source="sync",
                            message=f"自动同步备份 #{rec.id} 异常",
                            context=str(exc),
                        ))
                        db.commit()
                    except Exception:
                        pass
            results.append({"record_id": rec.id, "status": rec.status})
        # 保留期清理是连接级(扫描该连接所有记录),整批跑一次即可,不必逐 record
        if any_success:
            try:
                run_retention(db, crypto, conn, ctx["backup_dir"])
            except Exception:
                pass  # 保留清理失败不影响备份结果
        return {"results": results}
    finally:
        db.close()


async def backup_job(ctx, connection_id: int, record_ids: list[int]) -> dict:
    return await asyncio.to_thread(_run_backup_sync, ctx, connection_id, record_ids)


def _run_restore_sync(ctx, backup_record_id: int, target_connection_id: int, restore_record_id: int) -> dict:
    _, fernet_key = bootstrap_keys()
    crypto = Crypto(fernet_key.encode("ascii"))
    db = _session._SessionLocal()
    try:
        backup_record = db.get(BackupRecord, backup_record_id)
        if backup_record is None:
            raise ValueError(f"备份记录不存在: {backup_record_id}")
        target_conn = db.get(DbConnection, target_connection_id)
        if target_conn is None:
            raise ValueError(f"目标连接不存在: {target_connection_id}")
        reporter = ProgressReporter(restore_record_id, kind="restore")
        rec = run_restore(db, crypto, backup_record, target_conn, reporter, ctx["backup_dir"], restore_record_id)
        return {"record_id": rec.id, "status": rec.status}
    finally:
        db.close()


async def restore_job(ctx, backup_record_id: int, target_connection_id: int, restore_record_id: int) -> dict:
    return await asyncio.to_thread(_run_restore_sync, ctx, backup_record_id, target_connection_id, restore_record_id)


def _run_sync_sync(ctx, backup_record_id: int) -> dict:
    _, fernet_key = bootstrap_keys()
    crypto = Crypto(fernet_key.encode("ascii"))
    db = _session._SessionLocal()
    try:
        backup = db.get(BackupRecord, backup_record_id)
        if backup is None:
            raise ValueError(f"备份记录不存在: {backup_record_id}")
        result = run_sync(db, crypto, backup, ctx["backup_dir"])
        level = "error" if result["errors"] and not result["synced"] else "info"
        db.add(SystemLog(
            level=level, source="sync",
            message=f"同步备份 #{backup_record_id}:{len(result['synced'])} 成功,{len(result['errors'])} 失败",
            context=json.dumps(result, ensure_ascii=False),
        ))
        db.commit()
        return result
    finally:
        db.close()


async def sync_job(ctx, backup_record_id: int) -> dict:
    return await asyncio.to_thread(_run_sync_sync, ctx, backup_record_id)


def _run_verify_sync(ctx, record_id: int) -> dict:
    db = _session._SessionLocal()
    try:
        rec = db.get(BackupRecord, record_id)
        if rec is None or rec.status == "running":
            return {"record_id": record_id, "status": "skipped"}
        reporter = ProgressReporter(record_id)
        reporter.report("verify")
        try:
            rec = run_verify(db, rec, ctx["backup_dir"])
        except Exception as exc:
            # 兜底:意外异常转 failed,避免 running 占位永久卡死
            rec.verify_status = "failed"
            rec.verify_error = f"验证过程异常:{exc}"
            rec.verified_at = utcnow()
            db.commit()
            db.refresh(rec)
        reporter.report(rec.verify_status, rec.verify_error or "")
        if rec.verify_status == "failed":
            # 失败即告知(走既有失败通知开关),成功不通知避免噪音
            from app.bootstrap import bootstrap_keys
            from app.services.notifications import notify_generic

            _, fernet_key = bootstrap_keys()
            crypto = Crypto(fernet_key.encode("ascii"))
            conn = db.get(DbConnection, rec.connection_id)
            name = conn.name if conn else f"#{rec.connection_id}"
            try:
                notify_generic(db, crypto, kind="failure",
                               subject=f"[验证失败] {name}",
                               content=(f"数据库:{name}\n记录:#{rec.id}\n"
                                        f"库:{rec.db_name or '全部'}\n原因:{rec.verify_error}"))
            except Exception:
                pass  # 通知失败不影响验证结果
        return {"record_id": record_id, "status": rec.verify_status}
    finally:
        db.close()


async def verify_job(ctx, record_id: int) -> dict:
    return await asyncio.to_thread(_run_verify_sync, ctx, record_id)
