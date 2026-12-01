from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings
from app.bootstrap import bootstrap_keys
from app.core.crypto import Crypto
from app.db.session import init_engine, create_all, get_db
from app.services.account_service import ensure_account
from app.routers import health, auth, connections, jobs, backups, schedules, dashboard, restore, cloud, logs
from app.routers import settings as settings_router
from app.routers import self_backup as self_backup_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时补齐新列/回填(残留 running 记录由 worker 启动时统一收割,避免 web 重启误杀在途任务)
    from app.services.maintenance import migrate_schema, migrate_notification_channels
    db = next(get_db())
    try:
        migrate_schema(db)
        migrate_notification_channels(db, app.state.crypto)
    finally:
        db.close()

    # NFS/SMB 目的地启动重挂(单目的地失败记日志继续)
    from app.services.mount_service import remount_all

    _db2 = next(get_db())
    try:
        remount_all(_db2, app.state.crypto)
    finally:
        _db2.close()

    from app.services.scheduler import SchedulerService
    sched = SchedulerService(app)
    if settings.scheduler_enabled:
        await sched.start()
    app.state.scheduler = sched  # 始终存在,便于 CRUD(scheduler_enabled=False 时仅不入队触发)
    if getattr(app.state, "restore_info", None):
        # SQL 导入还原已在引擎初始化前完成,这里补记审计日志
        try:
            db3 = next(get_db())
            try:
                from app.db.models import SystemLog

                db3.add(SystemLog(level="warning", source="selfbackup",
                                  message=f"已从 SQL 导入恢复配置库:{app.state.restore_info}"))
                db3.commit()
            finally:
                db3.close()
        except Exception:
            pass
    try:
        yield
    finally:
        sched.stop()
        if getattr(app.state, "arq", None) is not None:
            try:
                close_fn = getattr(app.state.arq, "aclose", None) or getattr(app.state.arq, "close", None)
                if close_fn is not None:
                    res = close_fn()
                    if hasattr(res, "__await__"):
                        await res
            except Exception:
                pass
        from app.redis_client import close_async_redis
        await close_async_redis()


def create_app() -> FastAPI:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "sqlite").mkdir(parents=True, exist_ok=True)
    # SQL 导入还原(重启生效):必须在引擎初始化/任何连接之前执行
    from app.services.self_backup import maybe_restore

    restore_info = maybe_restore(settings.data_dir)
    secret_key, fernet_key = bootstrap_keys()

    init_engine(settings.sqlite_url)
    create_all()
    if settings.initial_admin_password:
        db = next(get_db())
        try:
            ensure_account(db, settings.initial_admin_user, settings.initial_admin_password)
        finally:
            db.close()

    app = FastAPI(
        title="DB Backup Agent",
        version="3.4.2",
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    from starlette.middleware.gzip import GZipMiddleware
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(SessionMiddleware, secret_key=secret_key, same_site="lax", https_only=settings.cookie_secure)
    app.state.crypto = Crypto(fernet_key.encode("ascii"))
    app.state.restore_info = restore_info
    app.state.arq = None
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
    app.include_router(connections.router, prefix="/api/v1/connections", tags=["connections"])
    app.include_router(jobs.router, prefix="/api/v1", tags=["jobs"])
    app.include_router(backups.router, prefix="/api/v1", tags=["backups"])
    app.include_router(schedules.router, prefix="/api/v1", tags=["schedules"])
    app.include_router(dashboard.router, prefix="/api/v1", tags=["dashboard"])
    app.include_router(restore.router, prefix="/api/v1", tags=["restore"])
    app.include_router(cloud.router, prefix="/api/v1", tags=["cloud"])
    app.include_router(settings_router.router, prefix="/api/v1", tags=["settings"])
    app.include_router(logs.router, prefix="/api/v1", tags=["logs"])
    app.include_router(self_backup_router.router, prefix="/api/v1", tags=["self-backup"])

    # 生产:托管前端 SPA(仅当 static_dir 存在;dev 由 Vite 服务,测试无该目录 → 跳过)
    static_dir = settings.static_dir
    if static_dir.exists():
        from fastapi.responses import FileResponse

        @app.get("/{full_path:path}")
        async def _spa(full_path: str):
            # 未知 /api/* 路径返回 404,不回退 SPA HTML
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            # 仅当解析后路径仍在 static_dir 内且是文件时才返回该文件;
            # 否则一律回退 index.html(客户端路由 + 防 ../../etc/passwd 遍历)。
            base = static_dir.resolve()
            candidate = (static_dir / full_path).resolve()
            if full_path and (candidate == base or base in candidate.parents) and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(static_dir / "index.html")

    return app


app = create_app()
