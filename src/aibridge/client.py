"""Client side of the daemon protocol (used by the CLI and by test scripts)."""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

from . import config


class DaemonNotRunning(RuntimeError):
    pass


def read_info() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(config.DAEMON_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def send(port: int, payload: Dict[str, Any], timeout: float = 30.0) -> Dict[str, Any]:
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf += chunk
    if not buf:
        raise DaemonNotRunning("daemon closed the connection without answering")
    return json.loads(buf.decode("utf-8"))


def call(op: str, args: Optional[Dict[str, Any]] = None, timeout: float = 1200.0,
         port: Optional[int] = None) -> Dict[str, Any]:
    info = read_info()
    if port is None:
        if not info:
            raise DaemonNotRunning("no daemon info; start one with: python -m aibridge up")
        port = int(info["port"])
    try:
        reply = send(port, {"op": op, "args": args or {}}, timeout=timeout)
    except (ConnectionRefusedError, socket.timeout, OSError) as exc:
        raise DaemonNotRunning("daemon not reachable on port %d (%s)" % (port, exc))
    if not reply.get("ok"):
        raise RuntimeError(reply.get("error", "unknown error"))
    return reply.get("result", {})


def status(port: Optional[int] = None) -> Dict[str, Any]:
    info = read_info()
    if port is None:
        if not info:
            raise DaemonNotRunning("no daemon info; start one with: python -m aibridge up")
        port = int(info["port"])
    reply = send(port, {"op": "__status__"}, timeout=10.0)
    if not reply.get("ok"):
        raise RuntimeError(reply.get("error"))
    return reply["result"]


def shutdown(port: Optional[int] = None) -> Dict[str, Any]:
    info = read_info()
    if port is None:
        if not info:
            return {"stopping": False, "reason": "no daemon"}
        port = int(info["port"])
    return send(port, {"op": "__shutdown__"}, timeout=10.0).get("result", {})


def start(port: int = config.DEFAULT_PORT, wait_seconds: float = 180.0) -> Dict[str, Any]:
    """Spawn a detached daemon and wait until it answers __status__."""
    existing = read_info()
    if existing:
        try:
            return status(int(existing["port"]))
        except Exception:
            pass
    config.ensure_dirs()
    log = open(config.DAEMON_LOG, "a", encoding="utf-8")
    flags = 0x00000008  # DETACHED_PROCESS
    proc = subprocess.Popen(
        [sys.executable, "-m", "aibridge", "serve", "--port", str(port)],
        cwd=str(config.ROOT), stdout=log, stderr=log, stdin=subprocess.DEVNULL,
        creationflags=flags if sys.platform == "win32" else 0,
        start_new_session=sys.platform != "win32",
    )
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        try:
            return status(port)
        except Exception:
            time.sleep(0.5)
    raise DaemonNotRunning("daemon did not become ready within %.0f s (see %s)"
                           % (wait_seconds, config.DAEMON_LOG))
