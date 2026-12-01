from __future__ import annotations
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Callable, Protocol


# 子进程默认超时(秒)。防止 DB 不可达时 dump 永久挂起、记录卡 running。
DEFAULT_TIMEOUT = 3600
_STDERR_CAP = 64 * 1024  # 仅保留 stderr 末尾 64 KiB,防大日志爆内存且不堵管道


class BackupCancelled(Exception):
    """取消信号在子进程执行期间触发(由 run_subprocess 抛出)。"""


def _kill(proc: subprocess.Popen) -> None:
    """先 terminate 再 kill,并 wait 收尾防止僵尸进程。"""
    try:
        proc.terminate()
    except Exception:
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass


def _start_reader(stream, *, max_bytes: int | None = None) -> tuple[threading.Thread | None, list[bytes]]:
    """后台线程持续排空子进程管道,避免 OS 64 KiB 管道缓冲区写满死锁。"""
    buf: list[bytes] = []
    if stream is None:
        return None, buf

    def _drain() -> None:
        total = 0
        try:
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    break
                if max_bytes is None:
                    buf.append(chunk)
                else:
                    buf.append(chunk)
                    total += len(chunk)
                    while total > max_bytes and len(buf) > 1:
                        removed = buf.pop(0)
                        total -= len(removed)
                    if total > max_bytes and buf:
                        buf[0] = buf[0][-max_bytes:]
                        total = len(buf[0])
        except Exception:
            pass
        finally:
            try:
                stream.close()
            except Exception:
                pass

    t = threading.Thread(target=_drain, daemon=True)
    t.start()
    return t, buf


def run_subprocess(
    argv: list[str],
    *,
    env: dict | None = None,
    stdin=None,
    stdout=None,
    timeout: int | None = DEFAULT_TIMEOUT,
    is_cancelled: Callable[[], bool] | None = None,
) -> None:
    """统一执行 dump/restore 子进程:

    - 以 Popen + 轮询运行,使 *执行期间* 的取消能即时 terminate 子进程;
    - 强制 timeout,避免 DB 不可达时永久挂起;
    - 后台线程持续排空 stderr,防 >64 KiB 管道阻塞死锁并保留尾部错误信息;
    - 取消 → 抛 BackupCancelled;超时/非零退出 → 抛 RuntimeError。"""
    proc = subprocess.Popen(argv, env=env, stdin=stdin, stdout=stdout, stderr=subprocess.PIPE)
    err_thread, err_buf = _start_reader(proc.stderr, max_bytes=_STDERR_CAP)
    start = time.monotonic()
    try:
        while True:
            try:
                proc.wait(timeout=1)
                break
            except subprocess.TimeoutExpired:
                pass
            if is_cancelled is not None and is_cancelled():
                _kill(proc)
                raise BackupCancelled()
            if timeout and time.monotonic() - start > timeout:
                _kill(proc)
                raise RuntimeError(f"命令超时({timeout}s): {argv[0]}")
    finally:
        if err_thread is not None:
            err_thread.join(timeout=2)
    if proc.returncode != 0:
        detail = b"".join(err_buf).decode("utf-8", "replace").strip()
        raise RuntimeError(f"命令失败(退出码 {proc.returncode}): {argv[0]}\n{detail}")


def run_subprocess_capture(
    argv: list[str],
    *,
    env: dict | None = None,
    timeout: int | None = DEFAULT_TIMEOUT,
    is_cancelled: Callable[[], bool] | None = None,
) -> str:
    """同 run_subprocess,但并发排空并捕获 stdout 与 stderr(防 >64 KiB 管道死锁)。
    取消 → BackupCancelled;超时/非零退出 → RuntimeError(含 stderr)。"""
    proc = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out_thread, out_buf = _start_reader(proc.stdout, max_bytes=None)
    err_thread, err_buf = _start_reader(proc.stderr, max_bytes=_STDERR_CAP)
    start = time.monotonic()
    try:
        while True:
            try:
                proc.wait(timeout=1)
                break
            except subprocess.TimeoutExpired:
                pass
            if is_cancelled is not None and is_cancelled():
                _kill(proc)
                raise BackupCancelled()
            if timeout and time.monotonic() - start > timeout:
                _kill(proc)
                raise RuntimeError(f"命令超时({timeout}s): {argv[0]}")
    finally:
        if out_thread is not None:
            out_thread.join(timeout=2)
        if err_thread is not None:
            err_thread.join(timeout=2)
    if proc.returncode != 0:
        detail = b"".join(err_buf).decode("utf-8", "replace").strip()
        raise RuntimeError(f"命令失败(退出码 {proc.returncode}): {argv[0]}\n{detail}")
    return b"".join(out_buf).decode("utf-8", "replace")


@dataclass
class ConnectionInfo:
    """已解密的连接信息(传给适配器执行 dump)。"""
    type: str
    host: str | None = None
    port: int | None = None
    db_name: str | None = None
    username: str | None = None
    password: str | None = None  # 明文(已用 Fernet 解出)


class BackupAdapter(Protocol):
    type: str

    def dump(self, info: ConnectionInfo, dest_path: str, *,
             is_cancelled: Callable[[], bool] | None = None) -> None:
        """执行 dump,把原始(未压缩)字节写入 dest_path。失败抛异常。"""
        ...

    def restore(self, info: ConnectionInfo, src_path: str, *,
                is_cancelled: Callable[[], bool] | None = None) -> None:
        """从 src_path(未压缩的原始 dump)执行还原。失败抛异常。"""
        ...


_REGISTRY: dict[str, BackupAdapter] = {}


def register_adapter(adapter: BackupAdapter) -> None:
    _REGISTRY[adapter.type] = adapter


def get_adapter(db_type: str) -> BackupAdapter:
    try:
        return _REGISTRY[db_type]
    except KeyError:
        raise ValueError(f"不支持的数据库类型: {db_type}")
