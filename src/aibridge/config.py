"""Paths, defaults and MATLAB session policy shared by every front end.

The repository can be used three ways and all of them resolve to the same paths:

    pip install -e .        -> package lives in <repo>/src/aibridge
    python -m aibridge ...  -> run from the repository root
    AIBRIDGE_HOME=<repo>    -> explicit override (used by MCP launchers)
"""
from __future__ import annotations

import os
from pathlib import Path


def _detect_root() -> Path:
    env = os.environ.get("AIBRIDGE_HOME")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve().parent          # .../src/aibridge
    for cand in (here.parent.parent, here.parent, here):
        if (cand / "matlab").is_dir() and (cand / "skill").is_dir():
            return cand
    return Path.cwd()


ROOT = _detect_root()
EXAMPLES_DIR = ROOT / "examples"
DEFAULT_MODEL = Path(os.environ.get(
    "AIBRIDGE_MODEL",
    str(EXAMPLES_DIR / "three_phase_bridge" / "three_phase_bridge.slx")))
MODEL_DIR = DEFAULT_MODEL.parent
RESULTS_DIR = Path(os.environ.get("AIBRIDGE_RESULTS", str(ROOT / "runs")))
LOGS_DIR = Path(os.environ.get("AIBRIDGE_LOGS", str(ROOT / "logs")))
MATLAB_DIR = ROOT / "matlab"
TRACE_FILE = LOGS_DIR / "trace.jsonl"
DAEMON_FILE = LOGS_DIR / "daemon.json"
DAEMON_LOG = LOGS_DIR / "daemon.log"

DEFAULT_PORT = int(os.environ.get("AIBRIDGE_PORT", "8765"))
# MATLAB release used for the engine install. Override with AIBRIDGE_MATLAB_ROOT.
MATLAB_ROOT = Path(os.environ.get("AIBRIDGE_MATLAB_ROOT", r"D:\matlab\1"))

# How to obtain a MATLAB session:
#   auto   - attach to an already shared MATLAB if one exists, else start our own
#   start  - always start a private (headless) MATLAB through the engine API
#   attach - only attach; fail if no shared session (this is what you want when
#            the user is looking at a Simulink model and wants to watch the AI work)
MATLAB_MODE = os.environ.get("AIBRIDGE_MODE", "auto").strip().lower()
MATLAB_SESSION = os.environ.get("AIBRIDGE_MATLAB_SESSION", "").strip() or None
# seconds to wait for the engine handshake (start_matlab / connect_matlab)
CONNECT_TIMEOUT = float(os.environ.get("AIBRIDGE_CONNECT_TIMEOUT", "180"))

# measurement window (seconds) used for every reported metric
DEFAULT_WINDOW = (0.14, 0.20)
# 0 keeps the model's own StopTime; 0.25 s is enough for steady state and ~2x faster
DEFAULT_STOP_TIME = 0.0


def ensure_dirs() -> None:
    for d in (RESULTS_DIR, LOGS_DIR):
        d.mkdir(parents=True, exist_ok=True)
