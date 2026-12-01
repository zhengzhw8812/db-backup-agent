"""NFS/SMB 目的地存储适配器:文件落到已挂载的共享目录。

挂载本身由 app/services/mount_service.py 负责(容器内 mount);
本适配器只操作挂载点内的文件,与 S3 适配器同构(test/upload/delete),
因此 SyncTarget、备份后同步、保留清理云联动零改动复用。"""
from __future__ import annotations
import os
import shutil
import tempfile
from pathlib import Path

from app.cloud.base import CloudConfig, register_storage


def _clean_prefix(prefix: str | None) -> str:
    if not prefix:
        return ""
    if "\x00" in prefix:
        raise ValueError("存储前缀不能包含空字节")
    if prefix.startswith("/"):
        raise ValueError("存储前缀不能为绝对路径")
    stripped = prefix.rstrip("/")
    if not stripped:
        return ""
    parts = [p for p in stripped.split("/") if p]
    if any(p in (".", "..") for p in parts) or "\\" in stripped:
        raise ValueError("存储前缀不能包含路径穿越字符")
    return "/".join(parts)


class ShareStorageAdapter:
    """provider=nfs/smb 共用的落盘适配器。cfg.mount_point 指向已挂载目录。"""

    def __init__(self, provider: str):
        self.provider = provider

    def _mount_root(self, cfg: CloudConfig) -> Path:
        if not cfg.mount_point or not os.path.ismount(cfg.mount_point):
            raise RuntimeError(f"挂载点不可用:{cfg.mount_point or '(未设置)'}(目的地未挂载或已失效)")
        return Path(cfg.mount_point).resolve()

    def _base(self, cfg: CloudConfig) -> Path:
        root = self._mount_root(cfg)
        clean = _clean_prefix(cfg.prefix)
        base = (root / clean).resolve() if clean else root
        if base != root and root not in base.parents:
            raise ValueError("存储前缀越出挂载目录")
        return base

    def _safe_target(self, cfg: CloudConfig, key: str) -> Path:
        if not key or "\x00" in key or key.startswith("/") or "\\" in key:
            raise ValueError(f"非法对象路径: {key!r}")
        base = self._base(cfg)
        target = (base / key).resolve()
        if base not in target.parents:
            raise ValueError(f"对象路径越出目标目录: {key!r}")
        return target

    def test(self, cfg: CloudConfig) -> None:
        base = self._base(cfg)
        base.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".probe-", dir=str(base))
        os.close(fd)
        probe = Path(tmp)
        try:
            probe.write_bytes(b"probe")
            if probe.read_bytes() != b"probe":
                raise RuntimeError("挂载点读写探针失败")
        finally:
            try:
                probe.unlink()
            except FileNotFoundError:
                pass

    def upload(self, cfg: CloudConfig, local_path: str, key: str) -> str:
        dest = self._safe_target(cfg, key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".upload-", dir=str(dest.parent))
        os.close(fd)
        try:
            shutil.copyfile(local_path, tmp)
            os.replace(tmp, dest)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        clean = _clean_prefix(cfg.prefix)
        return f"share://{clean}/{key}" if clean else f"share://{key}"

    def delete(self, cfg: CloudConfig, key: str) -> None:
        target = self._safe_target(cfg, key)
        try:
            target.unlink()
        except FileNotFoundError:
            pass  # 已不存在视为删除成功(幂等)

    def list_prefix(self, cfg: CloudConfig, prefix: str) -> list[str]:
        clean_sub = _clean_prefix(prefix)
        base = self._base(cfg)
        search_dir = (base / clean_sub).resolve() if clean_sub else base
        if search_dir != base and base not in search_dir.parents:
            raise ValueError("列举前缀越出目标目录")
        if not search_dir.exists():
            return []
        rel_prefix = f"{clean_sub}/" if clean_sub else ""
        return sorted(f"{rel_prefix}{p.name}" for p in search_dir.iterdir() if p.is_file())


register_storage(ShareStorageAdapter("nfs"))
register_storage(ShareStorageAdapter("smb"))
