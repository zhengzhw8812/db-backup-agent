"""NFS/SMB 目的的容器内挂载管理(配置存 SQLite,凭据 Fernet 解密)。

- 挂载点约定 /mnt/dest-<id>(容器层,重建容器后由启动重挂恢复);
- 幂等:os.path.ismount 为真则跳过;
- SMB 凭据经 MOUNT_ROOT/.creds 下 0600 临时文件传递(credentials= 引用),不进命令行,挂载后即删。"""
from __future__ import annotations
import json
import os
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.clock import utcnow
from app.core.crypto import Crypto
from app.db.models import CloudDestination, SystemLog

from app.config import settings

MOUNT_ROOT = settings.mount_root


def mount_point(dest_id: int) -> Path:
    return MOUNT_ROOT / f"dest-{dest_id}"


def is_mounted(dest_id: int) -> bool:
    return os.path.ismount(mount_point(dest_id))


def _run(argv: list[str]) -> None:
    proc = subprocess.run(argv, capture_output=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"挂载命令失败: {proc.stderr.decode('utf-8', 'replace').strip()}")


def _require_clean(cfg: dict, key: str, label: str) -> str:
    val = (cfg.get(key) or "").strip()
    if not val:
        raise ValueError(f"挂载配置缺少 {label}")
    if "\n" in val or "\r" in val or "\x00" in val:
        raise ValueError(f"挂载配置 {label} 包含非法控制字符")
    return val


def mount_destination(dest: CloudDestination, crypto: Crypto) -> None:
    """挂载单个 nfs/smb 目的地(幂等)。失败抛 RuntimeError/ValueError。"""
    mp = mount_point(dest.id)
    if os.path.ismount(mp):
        return
    cfg = json.loads(dest.mount_config or "{}")
    mp.mkdir(parents=True, exist_ok=True)

    if dest.provider == "nfs":
        server = _require_clean(cfg, "server", "server")
        export = _require_clean(cfg, "export", "export")
        if server.startswith("-"):
            raise ValueError("NFS 服务器地址不能以 '-' 开头")
        version = cfg.get("version", "nfs4")
        if version == "nfs3":
            argv = ["mount", "-t", "nfs", "-o", "vers=3,nolock", "--",
                    f"{server}:{export}", str(mp)]
        else:
            argv = ["mount", "-t", "nfs4", "-o", "vers=4.1", "--",
                    f"{server}:{export}", str(mp)]
        _run(argv)
    elif dest.provider == "smb":
        server = _require_clean(cfg, "server", "server")
        share = _require_clean(cfg, "share", "share")
        if server.startswith("-"):
            raise ValueError("SMB 服务器地址不能以 '-' 开头")
        username = (cfg.get("username") or "guest")
        password = crypto.decrypt(dest.mount_password_enc) if dest.mount_password_enc else ""
        domain = cfg.get("domain") or ""
        for field_val in (username, password, domain):
            if "\n" in field_val or "\r" in field_val or "\x00" in field_val:
                raise ValueError("SMB 凭据不能包含换行符")
        # 凭据走 0600 唯一临时文件,绝不让密码出现在命令行/进程列表
        creds_dir = MOUNT_ROOT / ".creds"
        creds_dir.mkdir(parents=True, exist_ok=True)
        lines = [f"username={username}", f"password={password}"]
        if domain:
            lines.append(f"domain={domain}")
        fd, creds_path = tempfile.mkstemp(prefix=f"dest-{dest.id}-", suffix=".creds", dir=str(creds_dir))
        try:
            with os.fdopen(fd, "w") as f:
                f.write("\n".join(lines) + "\n")
            argv = ["mount", "-t", "cifs", "-o", f"vers=3.0,credentials={creds_path}", "--",
                    f"//{server}/{share}", str(mp)]
            _run(argv)
        finally:
            try:
                os.unlink(creds_path)
            except FileNotFoundError:
                pass
    else:
        raise ValueError(f"provider {dest.provider} 不支持挂载")


def unmount_destination(dest_id: int) -> None:
    mp = mount_point(dest_id)
    if os.path.ismount(mp):
        r = subprocess.run(["umount", "-f", str(mp)], capture_output=True, timeout=60)
        if r.returncode != 0 and os.path.ismount(mp):
            # 静默失败会让"已卸载"成为假象(挂载点 busy/NFS 失联),调用方无从反馈
            stderr = (r.stderr or b"").decode(errors="replace")[:200]
            raise RuntimeError(f"卸载失败(rc={r.returncode}):{stderr}")
    try:
        mp.rmdir()
    except OSError:
        pass


def remount_all(db: Session, crypto: Crypto) -> None:
    """启动时重挂全部启用的 nfs/smb 目的地;单目的地失败记 error 后继续。"""
    dests = (
        db.query(CloudDestination)
        .filter(CloudDestination.enabled == True,  # noqa: E712
                CloudDestination.provider.in_(("nfs", "smb")))
        .all()
    )
    for d in dests:
        try:
            mount_destination(d, crypto)
        except Exception as exc:
            db.add(SystemLog(level="error", source="mount",
                             message=f"目的地 {d.name}(#{d.id})启动挂载失败:{exc}"))
            db.commit()
