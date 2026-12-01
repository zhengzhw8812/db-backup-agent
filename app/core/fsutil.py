from __future__ import annotations
import os
import shutil
from pathlib import Path


def safe_remove(path: Path | str) -> None:
    """删除文件或目录,忽略不存在/无权限等 OSError(清理中间产物用)。"""
    p = Path(path)
    try:
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p, ignore_errors=True)
        else:
            os.remove(p)
    except OSError:
        pass
