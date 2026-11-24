"""MCP stdio front end: exposes the same operations as MCP tools.

Protocol: JSON-RPC 2.0 over stdin/stdout, one JSON object per line (the MCP
stdio transport). Only the small subset an agent actually needs is implemented:
initialize, tools/list, tools/call, ping and the empty resource/prompt lists.

Point any MCP client at:
    <project>\.venv\Scripts\python.exe  -m  aibridge  mcp
"""
from __future__ import annotations

import json
import sys
import traceback
from typing import Any, Dict, Optional

from . import __version__, core, ops

PROTOCOL_FALLBACK = "2024-11-05"
SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")


def _log(message: str) -> None:
    print("[aibridge-mcp] %s" % message, file=sys.stderr, flush=True)


class McpFront:
    def __init__(self) -> None:
        self.bridge: Optional[core.Bridge] = None
        self.tool_map: Dict[str, str] = {}

    # ------------------------------------------------------------------ helpers
    def _bridge(self) -> core.Bridge:
        if self.bridge is None:
            self.bridge = core.Bridge()
        return self.bridge

    def _tools(self):
        tools = []
        self.tool_map.clear()
        for entry in ops.OPS.values():
            if not entry.mcp:
                continue
            tool = entry.tool()
            self.tool_map[tool["name"]] = entry.name
            tools.append(tool)
        return tools

    # ------------------------------------------------------------------ methods
    def initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        requested = (params or {}).get("protocolVersion") or PROTOCOL_FALLBACK
        version = requested if requested in SUPPORTED_PROTOCOLS else PROTOCOL_FALLBACK
        _log("initialize from %s (protocol %s -> %s)"
             % ((params or {}).get("clientInfo", {}).get("name", "?"), requested, version))
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "aibridge-matlab", "version": __version__},
            "instructions": (
                "MATLAB/Simulink bridge for power-electronics simulation. "
                "Typical flow: aib_ping -> aib_model_open -> aib_run_case(alpha=...) "
                "for each case -> aib_compare -> aib_plot_compare / aib_table_write. "
                "aib_run_case changes the firing angle, runs Simulink and returns the "
                "output voltage/current metrics plus a waveform CSV."
            ),
        }

    def tools_call(self, params: Dict[str, Any]) -> Dict[str, Any]:
        tool_name = params.get("name")
        if not self.tool_map:
            self._tools()
        op_name = self.tool_map.get(tool_name)
        if op_name is None:
            return _error_text("unknown tool %r" % (tool_name,))
        arguments = params.get("arguments") or {}
        try:
            result = ops.dispatch(self._bridge(), op_name, arguments, source="mcp")
        except Exception as exc:  # noqa: BLE001 - tool errors are results, not transport errors
            _log("tool %s failed: %r" % (tool_name, exc))
            return _error_text("%s: %s" % (type(exc).__name__, exc))
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}],
                "isError": False}

    def handle(self, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = message.get("method")
        msg_id = message.get("id")
        is_notification = msg_id is None

        try:
            if method == "initialize":
                result = self.initialize(message.get("params") or {})
            elif method in ("notifications/initialized", "initialized", "notifications/cancelled"):
                result = None
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self._tools()}
            elif method == "tools/call":
                result = self.tools_call(message.get("params") or {})
            elif method in ("resources/list", "resources/templates/list"):
                result = {"resources": []} if method == "resources/list" else {"resourceTemplates": []}
            elif method == "prompts/list":
                result = {"prompts": []}
            elif method in ("shutdown", "exit"):
                return None
            else:
                if is_notification:
                    return None
                return {"jsonrpc": "2.0", "id": msg_id,
                        "error": {"code": -32601, "message": "Method not found: %s" % method}}
        except Exception as exc:  # noqa: BLE001 - never kill the transport
            _log("handler error: %s\n%s" % (exc, traceback.format_exc(limit=3)))
            if is_notification:
                return None
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32603, "message": "internal error: %s" % exc}}

        if is_notification:
            return None
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def close(self) -> None:
        if self.bridge is not None:
            self.bridge.close()


def _error_text(text: str) -> Dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": True}


def main() -> int:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    _log("started, version %s" % __version__)
    front = McpFront()
    try:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError as exc:
                _log("bad JSON from client: %s" % exc)
                continue
            response = front.handle(message)
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    finally:
        front.close()
        _log("stdin closed, exiting")
    return 0


if __name__ == "__main__":
    sys.exit(main())
