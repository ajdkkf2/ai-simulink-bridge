"""Append-only audit log: what the AI asked for, what came back, how long it took.

This file is the evidence trail for the report: it shows which steps the AI
performed on its own (parameter change -> run -> read data) and when.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from typing import Any, Dict

from . import config

_lock = threading.Lock()


def log(op: str, args: Dict[str, Any], ok: bool, duration_ms: float,
        result: Any = None, error: str = None, source: str = "cli") -> None:
    config.ensure_dirs()
    record = {
        "ts": datetime.now().astimezone().isoformat(timespec="milliseconds"),
        "epoch": round(time.time(), 3),
        "source": source,
        "op": op,
        "args": args,
        "ok": ok,
        "duration_ms": round(duration_ms, 1),
    }
    if error:
        record["error"] = error
    if result is not None:
        record["result"] = _digest(result)
    line = json.dumps(record, ensure_ascii=False)
    with _lock, open(config.TRACE_FILE, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _digest(result: Any) -> Any:
    """Keep the trace readable: strip long waveform arrays from the log."""
    if isinstance(result, dict):
        out = {}
        for k, v in result.items():
            if isinstance(v, (list, tuple)) and len(v) > 12:
                out[k] = "<%d values>" % len(v)
            elif isinstance(v, dict):
                out[k] = _digest(v)
            else:
                out[k] = v
        return out
    return result
