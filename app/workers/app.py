from arq.connections import RedisSettings

from app.config import settings
from app.db.session import init_engine, create_all
from app.db import session as _session
from app.workers.jobs import backup_job, restore_job, sync_job, verify_job


async def on_startup(ctx):
    # web 进程可能在启动时执行 SQL 导入还原:等其完成再打开引擎,避免写到被替换的旧 inode
    from app.services.self_backup import wait_for_restore
    from app.services.maintenance import migrate_schema, reap_stale_running

    wait_for_restore(settings.data_dir)
    init_engine(settings.sqlite_url)
    create_all()
    db = _session._SessionLocal()
    try:
        migrate_schema(db)
        reap_stale_running(db)
    finally:
        db.close()
    backup_dir = settings.data_dir / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    ctx["backup_dir"] = backup_dir


class WorkerSettings:
    functions = [backup_job, restore_job, sync_job, verify_job]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    job_timeout = 4200
    on_startup = on_startup
