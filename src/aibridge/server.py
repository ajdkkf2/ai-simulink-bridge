"""Local daemon: keeps one warm MATLAB session and serves JSON lines over TCP.

One request per connection, one JSON object per line -- no framing library, no
dependency, and easy to drive from PowerShell, Python or any other agent.
"""
from __future__ import annotations

import json
import os
import socketserver
import sys
import threading
import time
import traceback
from datetime import datetime
from typing import Any, Dict

from . import config, core, ops


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, addr, bridge: core.Bridge, started_at: float):
        super().__init__(addr, _Handler)
        self.bridge = bridge
        self.started_at = started_at
        self.lock = threading.Lock()          # MATLAB is single-threaded: serialise calls


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        raw = self.rfile.readline(1 << 20)
        if not raw:
            return
        t0 = time.perf_counter()
        try:
            request = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            self._send({"ok": False, "error": "bad JSON: %s" % exc})
            return

        op = request.get("op", "")
        args: Dict[str, Any] = request.get("args") or {}

        if op == "__status__":
            self._send({"ok": True, "result": self._status()})
            return
        if op == "__shutdown__":
            self._send({"ok": True, "result": {"stopping": True}})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return

        try:
            with self.server.lock:
                result = ops.dispatch(self.server.bridge, op, args, source=request.get("source", "daemon"))
            self._send({"ok": True, "result": result,
                        "durationMs": round((time.perf_counter() - t0) * 1000, 1)})
        except Exception as exc:  # noqa: BLE001 - report every failure to the client
            self._send({"ok": False,
                        "error": "%s: %s" % (type(exc).__name__, exc),
                        "traceback": traceback.format_exc(limit=3),
                        "durationMs": round((time.perf_counter() - t0) * 1000, 1)})

    def _status(self) -> Dict[str, Any]:
        bridge = self.server.bridge
        return {
            "pid": os.getpid(),
            "port": self.server.server_address[1],
            "startedAt": datetime.fromtimestamp(self.server.started_at).isoformat(timespec="seconds"),
            "uptimeSeconds": round(time.time() - self.server.started_at, 1),
            "engineStarted": bridge.session.started,
            "model": bridge.model,
            "runs": len(bridge.runs),
        }

    def _send(self, payload: Dict[str, Any]) -> None:
        self.wfile.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))


def serve(port: int = config.DEFAULT_PORT, model_path=None, quiet: bool = False) -> int:
    config.ensure_dirs()
    bridge = core.Bridge(model_path=model_path)
    started_at = time.time()
    try:
        server = _Server(("127.0.0.1", port), bridge, started_at)
    except OSError as exc:
        print("cannot bind 127.0.0.1:%d (%s)" % (port, exc), file=sys.stderr)
        print("another daemon may already be running; try 'python -m aibridge status'", file=sys.stderr)
        return 2

    config.DAEMON_FILE.write_text(json.dumps({
        "pid": os.getpid(), "port": port,
        "startedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
    }, ensure_ascii=False), encoding="utf-8")
    if not quiet:
        print("aibridge daemon listening on 127.0.0.1:%d (pid %d)" % (port, os.getpid()), flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        bridge.close()
        try:
            info = json.loads(config.DAEMON_FILE.read_text(encoding="utf-8"))
            if info.get("pid") == os.getpid():
                config.DAEMON_FILE.unlink()
        except Exception:
            pass
        if not quiet:
            print("daemon stopped", flush=True)
    return 0
