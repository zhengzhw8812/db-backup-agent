from __future__ import annotations
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app import config
from app.db.session import get_db
from app.db.models import BackupRecord, RestoreRecord
from app.schemas.job import VerifyRunResponse
from app.deps import get_current_account
from app.schemas.job import BackupFileOut

router = APIRouter()


def _backup_dir() -> Path:
    # 经由模块读取,保证 reload 后仍指向当前 settings(conftest 测试会 reload)。
    return config.settings.data_dir / "backups"


def _resolve(record: BackupRecord) -> Path:
    """安全解析备份文件路径,防穿越。"""
    if not record.file_path:
        raise HTTPException(status_code=404, detail="文件不存在")
    base = _backup_dir().resolve()
    path = (base / record.file_path).resolve()
    if base not in path.parents:
        raise HTTPException(status_code=404, detail="文件不存在")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    return path


@router.get("/backups", response_model=list[BackupFileOut])
def list_backups(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                 db: Session = Depends(get_db), _=Depends(get_current_account)):
    return db.query(BackupRecord).order_by(BackupRecord.id.desc()).offset(offset).limit(limit).all()


@router.get("/backups/{record_id}/download")
def download(record_id: int, db: Session = Depends(get_db), _=Depends(get_current_account)):
    rec = db.get(BackupRecord, record_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="记录不存在")
    path = _resolve(rec)
    # 显式 application/gzip:命入 GZip 中间件默认排除表,避免对已压缩备份做二次压缩
    return FileResponse(path, filename=path.name, media_type="application/gzip")


@router.delete("/backups/{record_id}", status_code=204)
def delete_backup(record_id: int, request: Request, db: Session = Depends(get_db), _=Depends(get_current_account)):
    rec = db.get(BackupRecord, record_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="记录不存在")
    if rec.status == "running" or rec.verify_status == "running":
        raise HTTPException(status_code=409, detail="该备份正在执行或验证中,无法删除")
    active_restore = (
        db.query(RestoreRecord)
        .filter(RestoreRecord.backup_record_id == record_id, RestoreRecord.status == "running")
        .first()
    )
    if active_restore is not None:
        raise HTTPException(status_code=409, detail="该备份正在被恢复,无法删除")
    # 先删记录再删文件:若 commit 失败,文件仍在,记录也仍在(一致);反之会留指向缺失文件的记录
    file_path = None
    if rec.file_path:
        # 云联动按 file_path 属性判定(本地文件缺失不代表云端没有),且在本地删除之前;
        # 任一启用目标失败 → 502 并保留记录(可稍后重试),避免云副本永久孤儿化
        from app.services.sync_service import delete_cloud_copies

        _, cloud_failed = delete_cloud_copies(db, request.app.state.crypto, rec.connection_id, rec.file_path)
        if cloud_failed:
            raise HTTPException(status_code=502, detail="云端副本删除失败,已保留本地备份,请稍后重试")
        try:
            file_path = _resolve(rec)
        except HTTPException:
            file_path = None  # 文件已不在也允许删记录
    db.delete(rec); db.commit()
    if file_path is not None:
        try:
            file_path.unlink()
        except OSError:
            pass  # 文件已不在也算成功


@router.post("/backups/{record_id}/verify", response_model=VerifyRunResponse, status_code=202)
async def verify_backup(record_id: int, request: Request, db: Session = Depends(get_db), _=Depends(get_current_account)):
    rec = db.get(BackupRecord, record_id)
    if rec is None or rec.status != "success" or not rec.file_path:
        raise HTTPException(status_code=409, detail="仅可验证已成功且有文件的备份")
    if rec.verify_status == "running":
        raise HTTPException(status_code=409, detail="该备份已有验证在进行")
    # 进入 running 占位:防重复全文件扫描;verify_job 终态会覆盖为 passed/failed
    prev_status, prev_error = rec.verify_status, rec.verify_error
    rec.verify_status = "running"
    rec.verify_error = None
    db.commit()
    from app.routers.jobs import _get_arq

    try:
        arq = await _get_arq(request.app)
        await arq.enqueue_job("verify_job", record_id)
    except Exception as exc:
        rec.verify_status = prev_status
        rec.verify_error = prev_error
        db.commit()
        raise HTTPException(status_code=503, detail=f"任务队列不可用:{exc}")
    return VerifyRunResponse(record_id=record_id, status="queued")
