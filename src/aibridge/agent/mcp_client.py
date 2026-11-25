"""A tiny stdio MCP client, so the agent can borrow tools from other servers.

Why: the bridge itself exposes 20 operations, but knowing how to *build* a model
lives in MathWorks' Simulink Agentic Toolkit (`model_edit`, `model_read`, …).
Instead of reimplementing that, the agent can attach any MCP server and merge its
tools into the same function-calling list.

Only what an agent needs is implemented: initialize, tools/list, tools/call.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from collections import deque
from typing import Any, Dict, List, Optional, Sequence


class McpError(RuntimeError):
    """The MCP server failed to start or answered with an error."""


class McpServer:
    """One stdio MCP server subprocess."""

    def __init__(self, name: str, command: str, args: Sequence[str] = (),
                 env: Optional[Dict[str, str]] = None, timeout: float = 180.0,
                 cwd: Optional[str] = None):
        self.name = name
        self.command = command
        self.args = list(args)
        self.env = env
        self.timeout = timeout
        self.cwd = cwd
        self.proc: Optional[subprocess.Popen] = None
        self.tools: List[Dict[str, Any]] = []
        self._id = 0
        self._stderr: deque = deque(maxlen=40)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ startup
    def start(self) -> "McpServer":
        if self.proc is not None:
            return self
        env = dict(os.environ)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        if self.env:
            env.update(self.env)
        try:
            self.proc = subprocess.Popen(
                [self.command] + self.args,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                cwd=self.cwd, env=env)
        except OSError as exc:
            raise McpError("cannot start MCP server %r: %s" % (self.name, exc)) from exc
        threading.Thread(target=self._drain_stderr, daemon=True).start()
        self._request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "aibridge-agent", "version": "1.0.0"},
        })
        self._notify("notifications/initialized")
        self.tools = self._request("tools/list", {}).get("tools", [])
        return self

    def _drain_stderr(self) -> None:
        try:
            for line in self.proc.stderr:      # type: ignore[union-attr]
                self._stderr.append(line.rstrip())
        except Exception:
            pass

    # ------------------------------------------------------------------- prot
    def _send(self, message: Dict[str, Any]) -> None:
        assert self.proc and self.proc.stdin
        self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _notify(self, method: str, params: Optional[Dict[str, Any]] = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def _read_reply(self, want_id: int) -> Dict[str, Any]:
        assert self.proc and self.proc.stdout
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            box: Dict[str, Any] = {}

            def read() -> None:
                box["line"] = self.proc.stdout.readline()   # type: ignore[union-attr]

            thread = threading.Thread(target=read, daemon=True)
            thread.start()
            thread.join(max(1.0, deadline - time.time()))
            line = (box.get("line") or "").strip()
            if not line:
                if thread.is_alive():
                    raise McpError("MCP server %r timed out" % self.name)
                raise McpError("MCP server %r closed: %s"
                               % (self.name, " | ".join(self._stderr[-3:])))
            try:
                reply = json.loads(line)
            except json.JSONDecodeError:
                continue                     # progress line / log on stdout
            if reply.get("id") == want_id:
                return reply
        raise McpError("MCP server %r sent no matching reply" % self.name)

    def _request(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if self.proc is None:
            raise McpError("MCP server %r is not started" % self.name)
        with self._lock:
            self._id += 1
            want = self._id
            self._send({"jsonrpc": "2.0", "id": want, "method": method, "params": params})
            reply = self._read_reply(want)
        if "error" in reply:
            raise McpError("%s failed on %r: %s"
                           % (method, self.name, json.dumps(reply["error"])[:300]))
        return reply.get("result", {})

    # -------------------------------------------------------------------- tools
    def call(self, tool: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        result = self._request("tools/call", {"name": tool, "arguments": arguments})
        texts = [item.get("text", "") for item in result.get("content", [])
                 if item.get("type") == "text"]
        return {
            "server": self.name,
            "tool": tool,
            "isError": bool(result.get("isError")),
            "text": "\n".join(texts) if texts else json.dumps(result, ensure_ascii=False),
        }

    def close(self) -> None:
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        for stream in (proc.stdout, proc.stderr):
            try:
                if stream:
                    stream.close()
            except Exception:
                pass

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<McpServer %s tools=%d>" % (self.name, len(self.tools))


def load_config(path: str) -> List[McpServer]:
    """Read {"servers": [{"name","command","args","env"}]} from a JSON file."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    servers = []
    for entry in data.get("servers", []):
        if "command" not in entry:
            raise McpError("server entry without command: %r" % entry)
        servers.append(McpServer(
            name=entry.get("name") or os.path.basename(entry["command"]),
            command=entry["command"],
            args=entry.get("args", []),
            env=entry.get("env"),
            timeout=float(entry.get("timeout", 180)),
        ))
    return servers


def satk_server(matlab_root: str = "") -> McpServer:
    """Convenience: the MathWorks Simulink Agentic Toolkit MCP server, if installed."""
    home = os.path.expanduser("~")
    base = os.path.join(home, ".matlab", "agentic-toolkits")
    exe = os.path.join(base, "bin", "matlab-mcp-server.exe")
    ext = os.path.join(base, "simulink", "tools", "tools.json")
    if not os.path.isfile(exe):
        raise McpError("Simulink Agentic Toolkit not found at %s" % exe)
    args = ["--matlab-session-mode=existing", "--disable-telemetry=true"]
    if os.path.isfile(ext):
        args.append("--extension-file=" + ext)
    if matlab_root:
        args.append("--matlab-root=" + matlab_root)
    return McpServer(name="satk", command=exe, args=args, timeout=300)
