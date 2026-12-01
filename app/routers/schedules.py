from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_account
from app.schemas.schedule import ScheduleCreate, ScheduleUpdate, ScheduleOut
from app.services import schedule_service as svc

router = APIRouter()


@router.get("/schedules", response_model=list[ScheduleOut])
def list_(request: Request, db: Session = Depends(get_db), _=Depends(get_current_account)):
    rows = svc.list_schedules(db)
    sched = getattr(request.app.state, "scheduler", None)
    if sched is not None and sched.running:
        changed = False
        for s in rows:
            nxt = sched.next_run_at(s.id) if s.enabled else None
            if s.next_run_at != nxt:
                s.next_run_at = nxt
                changed = True
        if changed:
            db.commit()
    return rows


@router.post("/schedules", response_model=ScheduleOut, status_code=201)
def create(payload: ScheduleCreate, request: Request, db: Session = Depends(get_db), _=Depends(get_current_account)):
    s = svc.create_schedule(db, payload)
    try:
        request.app.state.scheduler.upsert(s)
    except Exception:
        # 调度注册失败 → 回滚刚建的记录,避免"存在但永不触发"的幽灵计划
        svc.delete_schedule(db, s.id)
        raise HTTPException(status_code=500, detail="调度注册失败")
    s.next_run_at = request.app.state.scheduler.next_run_at(s.id)
    db.commit(); db.refresh(s)
    return s


@router.put("/schedules/{sid}", response_model=ScheduleOut)
def update(sid: int, payload: ScheduleUpdate, request: Request, db: Session = Depends(get_db), _=Depends(get_current_account)):
    existing = svc._get(db, sid)
    snapshot = (existing.cron_expr, existing.enabled, existing.retention_days)
    s = svc.update_schedule(db, sid, payload)
    try:
        request.app.state.scheduler.upsert(s)
    except Exception:
        s.cron_expr, s.enabled, s.retention_days = snapshot
        db.commit()
        raise HTTPException(status_code=500, detail="调度注册失败")
    s.next_run_at = request.app.state.scheduler.next_run_at(s.id)
    db.commit(); db.refresh(s)
    return s


@router.delete("/schedules/{sid}", status_code=204)
def delete(sid: int, request: Request, db: Session = Depends(get_db), _=Depends(get_current_account)):
    request.app.state.scheduler.remove(sid)
    svc.delete_schedule(db, sid)
