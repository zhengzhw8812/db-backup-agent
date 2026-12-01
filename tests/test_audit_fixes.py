"""Regression tests for security, concurrency, adapter, and reliability fixes."""
from __future__ import annotations

import gzip
import json
import os
import sys
import tarfile
from importlib import reload
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.adapters.base import ConnectionInfo, run_subprocess_capture
from app.adapters.mysql import MysqlAdapter
from app.cloud.base import CloudConfig
from app.cloud.shares import ShareStorageAdapter
from app.core.archive import compress_file, sha256_of_file
from app.core.clock import utcnow
from app.core.crypto import Crypto
from app.db import session as _session
from app.db.models import BackupRecord, DbConnection, RestoreRecord, Schedule, SyncTarget, CloudDestination, SystemLog
from app.db.session import create_all, init_engine
from app.services.maintenance import reap_stale_running
from app.services.notifications import _send_feishu, _send_serverchan, notify_backup_result
from app.services.restore_service import run_restore
from app.services.verify_service import run_verify
from app.workers.jobs import _run_backup_sync
from app.workers.progress import ProgressReporter


@pytest.fixture
def authed(client):
    from app.services.account_service import ensure_account

    db = _session._SessionLocal()
    try:
        ensure_account(db, "admin", "pw")
    finally:
        db.close()
    client.post("/api/v1/auth/login", json={"username": "admin", "password": "pw"})
    return client


def test_run_subprocess_capture_handles_large_stdout_and_stderr():
    """Pipes > 64 KiB on both stdout and stderr must not deadlock."""
    script = (
        "import sys; "
        "sys.stdout.buffer.write(b'O' * 262144); sys.stdout.buffer.flush(); "
        "sys.stderr.buffer.write(b'E' * 131072); sys.stderr.buffer.flush()"
    )
    out = run_subprocess_capture([sys.executable, "-c", script], timeout=10)
    assert len(out) == 262144


def test_mysql_write_defaults_quotes_special_chars_and_blocks_newlines():
    a = MysqlAdapter()
    cnf = a._write_defaults(ConnectionInfo(type="mysql", host="127.0.0.1", username="u", password='a#b"c\\d'))
    try:
        text = Path(cnf).read_text()
        assert 'password = "a#b\\"c\\\\d"' in text
    finally:
        os.unlink(cnf)

    with pytest.raises(ValueError):
        a._write_defaults(ConnectionInfo(type="mysql", host="h", username="u\nssl=0", password="p"))


def test_sqlite_path_bypasses_blocked(authed):
    # 1. Type-switch bypass
    r = authed.post("/api/v1/connections", json={"name": "pg1", "type": "pg", "db_name": "/etc/shadow"})
    assert r.status_code == 201
    cid = r.json()["id"]
    r2 = authed.put(f"/api/v1/connections/{cid}", json={"type": "sqlite"})
    assert r2.status_code == 400

    # 2. db_names bypass
    r3 = authed.post("/api/v1/connections", json={"name": "sq1", "type": "sqlite", "db_names": ["/etc/shadow"]})
    assert r3.status_code == 400

    # 3. Protected keys/sqlite subdirs inside data_dir
    r4 = authed.post("/api/v1/connections", json={"name": "sq2", "type": "sqlite", "db_name": "keys/keys.json"})
    assert r4.status_code == 400
    r5 = authed.post("/api/v1/connections", json={"name": "sq3", "type": "sqlite", "db_name": "sqlite/app.db"})
    assert r5.status_code == 400


def test_cross_type_restore_rejected_and_sqlite_targets_target_conn(tmp_path):
    init_engine(f"sqlite:///{tmp_path / 't.db'}")
    create_all()
    crypto = Crypto(Fernet.generate_key())
    from app import config as app_config

    orig_dir = app_config.settings.data_dir
    app_config.settings.data_dir = tmp_path
    try:
        db = _session._SessionLocal()
        src_db = tmp_path / "prod.db"
        dst_db = tmp_path / "staging.db"
        src_db.write_bytes(b"prod-bytes")
        dst_db.write_bytes(b"old-staging")

        c_src = DbConnection(name="prod", type="sqlite", db_name=str(src_db))
        c_dst = DbConnection(name="staging", type="sqlite", db_name=str(dst_db))
        c_pg = DbConnection(name="pg", type="pg", db_name="app")
        db.add_all([c_src, c_dst, c_pg])
        db.commit()
        db.refresh(c_src); db.refresh(c_dst); db.refresh(c_pg)

        bdir = tmp_path / "backups"; bdir.mkdir()
        raw = bdir / "src.raw"; raw.write_bytes(b"restored-payload")
        gz = bdir / "sqlite_1_1.sql.gz"
        compress_file(raw, gz)
        bk = BackupRecord(
            connection_id=c_src.id, db_name=str(src_db), trigger="manual",
            status="success", file_path=gz.name, size=gz.stat().st_size,
            checksum=sha256_of_file(gz), started_at=utcnow(), finished_at=utcnow(),
        )
        db.add(bk); db.commit(); db.refresh(bk)

        rr = RestoreRecord(backup_record_id=bk.id, target_connection_id=c_dst.id, status="running", started_at=utcnow())
        db.add(rr); db.commit(); db.refresh(rr)

        class FakeRep:
            def report(self, *a, **k): pass
            def is_cancelled(self): return False

        out = run_restore(db, crypto, bk, c_dst, FakeRep(), bdir, rr.id)
        assert out.status == "success"
        assert dst_db.read_bytes() == b"restored-payload"
        assert src_db.read_bytes() == b"prod-bytes"  # 源生产文件不被误覆写

        # Cross-type restore fails
        rr2 = RestoreRecord(backup_record_id=bk.id, target_connection_id=c_pg.id, status="running", started_at=utcnow())
        db.add(rr2); db.commit(); db.refresh(rr2)
        out2 = run_restore(db, crypto, bk, c_pg, FakeRep(), bdir, rr2.id)
        assert out2.status == "failed"
        assert "不匹配" in (out2.error or "")
        db.close()
    finally:
        app_config.settings.data_dir = orig_dir


def test_share_prefix_traversal_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(os.path, "ismount", lambda p: True)
    a = ShareStorageAdapter("nfs")
    for bad in ("/etc", "../../etc", "sub/../../etc"):
        cfg = CloudConfig(endpoint="", access_key="", secret_key="", bucket="",
                          mount_point=str(tmp_path), prefix=bad)
        with pytest.raises(ValueError):
            a.test(cfg)


def test_verify_enqueue_failure_reverts_and_reap_clears_verify_running(authed, tmp_path):
    from app.db.models import BackupRecord, DbConnection
    db = _session._SessionLocal()
    c = DbConnection(name="c", type="pg")
    db.add(c); db.commit(); db.refresh(c)
    rec = BackupRecord(connection_id=c.id, trigger="manual", status="success", file_path="a.sql.gz", started_at=utcnow())
    db.add(rec); db.commit(); db.refresh(rec)
    rid = rec.id
    db.close()

    class BoomArq:
        async def enqueue_job(self, *a): raise RuntimeError("redis down")

    authed.app.state.arq = BoomArq()
    r = authed.post(f"/api/v1/backups/{rid}/verify")
    assert r.status_code == 503

    db = _session._SessionLocal()
    rec2 = db.get(BackupRecord, rid)
    assert rec2.verify_status is None  # 已回滚,不卡死在 running
    rec2.verify_status = "running"
    db.commit()
    assert reap_stale_running(db) == 1
    db.refresh(rec2)
    assert rec2.verify_status == "failed"
    db.close()


def test_delete_connection_removes_scheduler_job(authed):
    cid = authed.post("/api/v1/connections", json={"name": "c1", "type": "pg"}).json()["id"]
    sid = authed.post("/api/v1/schedules", json={"connection_id": cid, "cron_expr": "0 2 * * *", "enabled": True}).json()["id"]
    removed = []
    orig_remove = authed.app.state.scheduler.remove
    authed.app.state.scheduler.remove = lambda x: (removed.append(x), orig_remove(x))
    assert authed.delete(f"/api/v1/connections/{cid}").status_code == 204
    assert sid in removed


def test_backup_sync_auto_triggers_cloud_upload(tmp_path, monkeypatch):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr("app.workers.jobs.bootstrap_keys", lambda: ("secret", key))
    monkeypatch.setattr("app.workers.jobs.ProgressReporter", lambda rid: type("R", (), {"report": lambda *a, **k: None, "is_cancelled": lambda self: False})())
    monkeypatch.setattr("app.services.backup_service.get_adapter", lambda t: type("A", (), {"dump": lambda self, info, dest, **k: Path(dest).write_bytes(b"-- sql")})())

    uploaded = []
    monkeypatch.setattr("app.workers.jobs.run_sync", lambda db, crypto, rec, bdir: uploaded.append(rec.id) or {"synced": [{"target_id": 1}], "errors": []})

    init_engine(f"sqlite:///{tmp_path / 't.db'}")
    create_all()
    bdir = tmp_path / "backups"; bdir.mkdir()
    db = _session._SessionLocal()
    conn = DbConnection(name="c", type="pg")
    db.add(conn); db.commit(); db.refresh(conn)
    rec = BackupRecord(connection_id=conn.id, trigger="manual", status="running", started_at=utcnow())
    db.add(rec); db.commit(); db.refresh(rec)
    cid, rid = conn.id, rec.id
    db.close()

    res = _run_backup_sync({"backup_dir": bdir}, cid, [rid])
    assert res["results"][0]["status"] == "success"
    assert uploaded == [rid]


def test_notifications_ssrf_json_errors_and_cancelled(tmp_path, monkeypatch):
    with pytest.raises(ValueError):
        _send_feishu({"webhook": "http://127.0.0.1:8000/hook"}, "hi")
    with pytest.raises(ValueError):
        _send_feishu({"webhook": "https://169.254.169.254/latest"}, "hi")

    monkeypatch.setattr("app.services.notifications._http_post", lambda url, **kw: {"code": 19021, "msg": "sign match fail"})
    with pytest.raises(RuntimeError):
        _send_feishu({"webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/abc"}, "hi")
    with pytest.raises(RuntimeError):
        _send_serverchan({"sendkey": "SCT123"}, "t", "c")

    # Cancelled backups do not send failure notifications
    init_engine(f"sqlite:///{tmp_path / 'n.db'}")
    create_all()
    db = _session._SessionLocal()
    c = DbConnection(name="c", type="pg")
    r = BackupRecord(connection_id=1, trigger="manual", status="cancelled")
    assert notify_backup_result(db, Crypto(Fernet.generate_key()), c, r) == []
    db.close()


def test_verify_supports_concatenated_gzip(tmp_path):
    init_engine(f"sqlite:///{tmp_path / 'v.db'}")
    create_all()
    bdir = tmp_path / "backups"; bdir.mkdir()
    p = bdir / "multi.sql.gz"
    p.write_bytes(gzip.compress(b"part1") + gzip.compress(b"part2"))

    db = _session._SessionLocal()
    c = DbConnection(name="c", type="pg"); db.add(c); db.commit(); db.refresh(c)
    rec = BackupRecord(connection_id=c.id, trigger="manual", status="success",
                       file_path=p.name, checksum=sha256_of_file(p), started_at=utcnow())
    db.add(rec); db.commit(); db.refresh(rec)
    out = run_verify(db, rec, bdir)
    assert out.verify_status == "passed"
    db.close()


def test_spa_returns_404_for_unknown_api_route(tmp_path, monkeypatch):
    static_dir = tmp_path / "dist"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html>SPA</html>")
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("APP_STATIC_DIR", str(static_dir))
    from app import config
    reload(config)
    from app import main
    reload(main)
    with TestClient(main.app) as c:
        assert c.get("/api/v1/does-not-exist").status_code == 404
        assert c.get("/connections").status_code == 200
