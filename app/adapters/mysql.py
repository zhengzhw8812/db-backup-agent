from __future__ import annotations
from pathlib import Path
import os
import tempfile
from typing import Callable

from app.adapters.base import ConnectionInfo, DEFAULT_TIMEOUT, register_adapter, run_subprocess, run_subprocess_capture
from app.core.archive import compress_file


def _cnf_val(val: str) -> str:
    """校验并转义 MySQL defaults-extra-file 选项值,防止换行注入及 #/; 截断密码。"""
    if "\n" in val or "\r" in val:
        raise ValueError("连接凭据/主机配置不能包含换行符")
    escaped = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


class MysqlAdapter:
    type = "mysql"

    def argv(self, info: ConnectionInfo, defaults_file: str) -> list[str]:
        cmd = ["mysqldump", f"--defaults-extra-file={defaults_file}"]
        if info.host:
            cmd += ["-h", info.host]
        if info.port:
            cmd += ["-P", str(info.port)]
        if info.db_name:
            cmd += [info.db_name]
        else:
            cmd += ["--all-databases"]
        return cmd

    def _write_defaults(self, info: ConnectionInfo) -> str:
        lines = ["[client]"]
        if info.username:
            lines.append(f"user = {_cnf_val(info.username)}")
        if info.password:
            lines.append(f"password = {_cnf_val(info.password)}")
        if info.port:
            lines.append(f"port = {info.port}")
        if info.host:
            lines.append(f"host = {_cnf_val(info.host)}")
        fd, path = tempfile.mkstemp(prefix="my.", suffix=".cnf")
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(lines) + "\n")
        os.chmod(path, 0o600)
        return path

    def dump(self, info: ConnectionInfo, dest_path: str, *,
             is_cancelled: Callable[[], bool] | None = None) -> None:
        defaults_file = self._write_defaults(info)
        try:
            with open(dest_path, "wb") as f:
                run_subprocess(self.argv(info, defaults_file), stdout=f, is_cancelled=is_cancelled)
        finally:
            try:
                os.unlink(defaults_file)
            except OSError:
                pass

    def restore_argv(self, info: ConnectionInfo, defaults_file: str) -> list[str]:
        cmd = ["mysql", f"--defaults-extra-file={defaults_file}"]
        if info.host:
            cmd += ["-h", info.host]
        if info.port:
            cmd += ["-P", str(info.port)]
        if info.db_name:
            cmd += [info.db_name]
        return cmd

    def restore(self, info: ConnectionInfo, src_path: str, *,
                is_cancelled: Callable[[], bool] | None = None) -> None:
        defaults_file = self._write_defaults(info)
        try:
            with open(src_path, "rb") as f:
                run_subprocess(self.restore_argv(info, defaults_file), stdin=f, is_cancelled=is_cancelled)
        finally:
            try:
                os.unlink(defaults_file)
            except OSError:
                pass

    def test(self, info: ConnectionInfo, *, is_cancelled: Callable[[], bool] | None = None) -> None:
        """连接/认证探测:mysql -e 'select 1'(走 defaults-extra-file,密码不上 argv)。"""
        defaults_file = self._write_defaults(info)
        try:
            cmd = ["mysql", f"--defaults-extra-file={defaults_file}"]
            if info.host:
                cmd += ["-h", info.host]
            if info.port:
                cmd += ["-P", str(info.port)]
            if info.db_name:
                cmd += [info.db_name]
            cmd += ["-e", "select 1"]
            run_subprocess(cmd, timeout=10, is_cancelled=is_cancelled)
        finally:
            try:
                os.unlink(defaults_file)
            except OSError:
                pass


    _SYSTEM_DBS = {"information_schema", "performance_schema", "sys", "mysql"}

    def list_databases(self, info: ConnectionInfo, *, is_cancelled: Callable[[], bool] | None = None) -> list[str]:
        """列出该账号有 SELECT 权限的库:SHOW DATABASES 由 MySQL 按权限过滤,
        再剔除系统库。密码走 defaults-extra-file,不上 argv。"""
        defaults_file = self._write_defaults(info)
        try:
            cmd = ["mysql", f"--defaults-extra-file={defaults_file}", "-B", "-N", "-e", "SHOW DATABASES"]
            if info.host:
                cmd[2:2] = [f"-h{info.host}"]
            if info.port:
                cmd[2:2] = [f"-P{info.port}"]
            out = run_subprocess_capture(cmd, timeout=10, is_cancelled=is_cancelled)
            return [ln.strip() for ln in out.splitlines()
                    if ln.strip() and ln.strip() not in self._SYSTEM_DBS]
        finally:
            try:
                os.unlink(defaults_file)
            except OSError:
                pass


    def dump_set(self, info: ConnectionInfo, db_names: list[str], dest_path: str | Path, *,
                 is_cancelled: Callable[[], bool] | None = None) -> Path:
        """多库备份集:流式 mysqldump --databases 到临时 SQL 文件 → gzip(避免大库管道死锁与内存膨胀)。"""
        defaults = self._write_defaults(info)
        tmp_fd, tmp_sql = tempfile.mkstemp(prefix="myset.", suffix=".sql", dir=str(Path(dest_path).parent))
        os.close(tmp_fd)
        try:
            argv = ["mysqldump", f"--defaults-extra-file={defaults}",
                    "--databases", *db_names]
            with open(tmp_sql, "wb") as fout:
                run_subprocess(argv, stdout=fout, timeout=DEFAULT_TIMEOUT, is_cancelled=is_cancelled)
            compress_file(Path(tmp_sql), Path(dest_path))
        finally:
            for p in (defaults, tmp_sql):
                try:
                    os.unlink(p)
                except OSError:
                    pass
        return Path(dest_path)


register_adapter(MysqlAdapter())
