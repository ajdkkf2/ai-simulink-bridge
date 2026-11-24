"""Persistent MATLAB session and the state shared by all front ends."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import config


class MatlabNotAvailable(RuntimeError):
    """matlab.engine is missing or MATLAB refused to start."""


class MatlabCallTimeout(RuntimeError):
    """A MATLAB call exceeded its budget; the session is recycled."""


class MatlabSession:
    """A single MATLAB process kept alive between tool calls.

    Starting MATLAB costs ~12 s and loading the Simulink model another ~13 s, so
    the session is started lazily once and reused. That is the whole reason the
    bridge exists: without it every "run a simulation" request would pay ~25 s
    of startup.
    """

    def __init__(self, matlab_dir: Optional[Path] = None, workdir: Optional[Path] = None):
        self.matlab_dir = Path(matlab_dir or config.MATLAB_DIR)
        self.workdir = Path(workdir or config.ROOT)
        self._eng = None
        self._lock = threading.Lock()
        self._broken = False
        self._started_at: Optional[float] = None
        self.startup_seconds: Optional[float] = None
        self.calls = 0
        # "start" = we launched a private MATLAB, "attach" = borrowed the user's
        self.mode: Optional[str] = None
        self.session_name: Optional[str] = None
        self.owns_matlab = False
        self.matlab_pid: Optional[int] = None

    # ---------------------------------------------------------------- lifecycle
    @property
    def started(self) -> bool:
        return self._eng is not None and not self._broken

    def _acquire(self):
        """Connect to a shared MATLAB or start a private one.

        Returns (engine, mode, session_name, owns_matlab). Kept separate from
        start() so the handshake can be wrapped in a timeout: connect_matlab()
        blocks forever if the target MATLAB is stuck in `pause`.
        """
        import matlab.engine

        mode = config.MATLAB_MODE
        shared = ()
        if mode in ("auto", "attach"):
            try:
                shared = matlab.engine.find_matlab()
            except Exception:
                shared = ()

        if shared and mode in ("auto", "attach"):
            name = config.MATLAB_SESSION or shared[0]
            if name not in shared:
                raise MatlabNotAvailable(
                    "shared session %r not found; available: %s" % (name, ", ".join(shared)))
            try:
                eng = matlab.engine.connect_matlab(name)
            except Exception as exc:
                raise MatlabNotAvailable("cannot attach to %r: %r" % (name, exc)) from exc
            return eng, "attach", name, False
        if mode == "attach":
            raise MatlabNotAvailable(
                "no shared MATLAB session found. In MATLAB run `matlab.engine.shareEngine` "
                "(or start it with `matlab -nodesktop -r \"matlab.engine.shareEngine\"`), "
                "then retry.")
        try:
            eng = matlab.engine.start_matlab()
        except Exception as exc:
            raise MatlabNotAvailable("MATLAB engine failed to start: %r" % (exc,)) from exc
        return eng, "start", None, True

    def start(self) -> None:
        if self.started:
            return
        try:
            import matlab.engine  # noqa: F401
        except Exception as exc:  # pragma: no cover - environment specific
            raise MatlabNotAvailable(
                "matlab.engine is not importable (%r). Run setup_env.ps1 first, "
                "and make sure the venv's Python is 3.9-3.12." % (exc,)
            ) from exc

        t0 = time.time()
        box: Dict[str, Any] = {}

        def work() -> None:
            try:
                box["result"] = self._acquire()
            except BaseException as exc:  # noqa: BLE001 - re-raised below
                box["error"] = exc

        th = threading.Thread(target=work, daemon=True)
        th.start()
        th.join(config.CONNECT_TIMEOUT)
        if th.is_alive():
            raise MatlabNotAvailable(
                "MATLAB handshake (mode=%s) got no answer within %.0f s. "
                "A MATLAB stuck in pause()/a modal dialog cannot accept a connection."
                % (config.MATLAB_MODE, config.CONNECT_TIMEOUT))
        if "error" in box:
            err = box["error"]
            if isinstance(err, MatlabNotAvailable):
                raise err
            raise MatlabNotAvailable(str(err)) from err

        eng, mode, name, owns = box["result"]
        self._eng = eng
        self.mode = mode
        self.session_name = name
        self.owns_matlab = owns
        self.startup_seconds = time.time() - t0
        self._started_at = time.time()
        self._broken = False
        try:
            self.matlab_pid = int(self._eng.eval("feature('getpid')", nargout=1))
        except Exception:
            self.matlab_pid = None

        # make the helper .m files visible on both paths
        self._eng.addpath(str(self.matlab_dir), nargout=0)
        try:
            self._eng.cd(str(self.workdir), nargout=0)
        except Exception:
            pass
        if self.owns_matlab:
            # do not touch the build folders of a MATLAB the user is working in
            self.eval_quiet(
                "try, Simulink.fileGenControl('set','CacheFolder',fullfile(pwd,'logs','cache'),"
                "'CodeGenFolder',fullfile(pwd,'logs','codegen'),'createDir',true); catch, end"
            )

    def quit(self) -> None:
        eng, self._eng = self._eng, None
        if eng is None:
            return
        if not self.owns_matlab:
            # borrowed session: just drop the connection, leave MATLAB running
            self.mode = "detached"
            return
        try:
            eng.quit()
        except Exception:
            pass

    # ------------------------------------------------------------------- calls
    def eval_quiet(self, code: str) -> bool:
        try:
            self._eng.eval(code, nargout=0)
            return True
        except Exception:
            return False

    def eval_str(self, code: str) -> Any:
        return self._eng.eval(code, nargout=1)

    def call_json(self, func: str, *args: Any, timeout: float = 900.0) -> Any:
        """Call a MATLAB function that returns a JSON string; parse it here."""
        self.start()
        if self._broken:
            raise MatlabNotAvailable("MATLAB session is broken; restart the bridge")

        # MATLAB keeps compiled function files in memory; dropping them keeps the
        # bridge honest when the .m helpers are edited during a session.
        self._eng.clear("functions", nargout=0)

        box: Dict[str, Any] = {}

        def work() -> None:
            try:
                box["value"] = getattr(self._eng, func)(*args, nargout=1)
            except BaseException as exc:  # noqa: BLE001 - re-raised in the caller
                box["error"] = exc

        with self._lock:
            th = threading.Thread(target=work, daemon=True)
            th.start()
            th.join(timeout)
            if th.is_alive():
                self._broken = True
                # recycling may itself block; do it off the caller's thread
                threading.Thread(target=self.quit, daemon=True).start()
                raise MatlabCallTimeout(
                    "%s did not finish within %.0f s; MATLAB session recycled" % (func, timeout)
                )
        if "error" in box:
            err = box["error"]
            # a MATLAB error should not poison the session
            raise RuntimeError(str(getattr(err, "message", err))) from err
        self.calls += 1
        raw = box["value"]
        if isinstance(raw, str):
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return {"raw": raw}
        return raw

    # ------------------------------------------------------------------- state
    def info(self) -> Dict[str, Any]:
        return {
            "engineStarted": self.started,
            "sessionMode": self.mode,
            "sessionName": self.session_name,
            "ownsMatlab": self.owns_matlab,
            "matlabPid": self.matlab_pid,
            "startupSeconds": None if self.startup_seconds is None else round(self.startup_seconds, 1),
            "uptimeSeconds": None if self._started_at is None else round(time.time() - self._started_at, 1),
            "matlabCalls": self.calls,
            "matlabDir": str(self.matlab_dir),
            "pid": os.getpid(),
        }


class Bridge:
    """Bridge state: the MATLAB session plus the runs performed in this process."""

    def __init__(self, model_path: Optional[Path] = None,
                 results_dir: Optional[Path] = None,
                 matlab_dir: Optional[Path] = None):
        config.ensure_dirs()
        self.session = MatlabSession(matlab_dir=matlab_dir)
        self.model_path = Path(model_path or config.DEFAULT_MODEL)
        self.results_dir = Path(results_dir or config.RESULTS_DIR)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.model: Optional[str] = None
        self.model_info: Optional[Dict[str, Any]] = None
        self.runs: List[Dict[str, Any]] = []          # ordered metrics of every run
        self.run_counter = 0

    # ----------------------------------------------------------------- helpers
    def ensure_model(self) -> str:
        """Load the base model on first use; cheap afterwards."""
        if self.model:
            return self.model
        self.open_model(self.model_path)
        return self.model

    def open_model(self, path: Optional[Path]) -> Dict[str, Any]:
        path = Path(path or self.model_path)
        if not path.is_absolute():
            path = (config.ROOT / path).resolve()
        if not path.exists():
            raise FileNotFoundError("model not found: %s" % path)
        t0 = time.time()
        info = self.session.call_json("aib_open_model", str(path), timeout=300.0)
        info["loadSeconds"] = round(time.time() - t0, 1)
        self.model = info.get("model")
        self.model_info = info
        self.model_path = path
        return info

    def next_run_id(self, alpha: float) -> str:
        self.run_counter += 1
        return "a%03d_r%02d" % (int(round(alpha)), self.run_counter)

    def close(self) -> None:
        self.session.quit()
