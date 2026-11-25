"""Expose bridge operations - and optionally another MCP server's tools - to an LLM."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .. import ops
from ..core import Bridge
from .mcp_client import McpServer

VALID_NAME = re.compile(r"[^a-zA-Z0-9_-]")
MAX_NAME = 64


def tool_name(op_name: str) -> str:
    """run.case -> aib_run_case (same naming as the MCP front end)."""
    return "aib_" + op_name.replace(".", "_")


def _remote_name(server: str, tool: str) -> str:
    name = "mcp_%s_%s" % (VALID_NAME.sub("_", server), VALID_NAME.sub("_", tool))
    return name[:MAX_NAME]


def build_tools(servers: Optional[Sequence[McpServer]] = None
                ) -> Tuple[List[Dict[str, Any]], Dict[str, str],
                           Dict[str, Tuple[McpServer, str]]]:
    """Return (OpenAI tool specs, local {tool: op}, remote {tool: (server, tool)})."""
    specs: List[Dict[str, Any]] = []
    local: Dict[str, str] = {}
    remote: Dict[str, Tuple[McpServer, str]] = {}

    for entry in ops.OPS.values():
        name = tool_name(entry.name)
        local[name] = entry.name
        specs.append({"type": "function",
                      "function": {"name": name,
                                   "description": entry.summary,
                                   "parameters": entry.schema}})

    for server in servers or ():
        for tool in server.tools:
            name = _remote_name(server.name, tool["name"])
            if name in local or name in remote:
                continue                       # never shadow the bridge's own ops
            remote[name] = (server, tool["name"])
            specs.append({
                "type": "function",
                "function": {
                    "name": name,
                    "description": "[%s] %s" % (server.name,
                                                (tool.get("description") or "").strip()),
                    "parameters": tool.get("inputSchema")
                                  or {"type": "object", "properties": {}},
                },
            })
    return specs, local, remote


def dispatch_tool(bridge: Bridge, local: Dict[str, str], name: str, arguments: Any,
                  remote: Optional[Dict[str, Tuple[McpServer, str]]] = None
                  ) -> Dict[str, Any]:
    """Run one tool call coming back from the model."""
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError as exc:
            return {"error": "arguments are not valid JSON: %s" % exc}
    if not isinstance(arguments, dict):
        return {"error": "arguments must be a JSON object"}

    if name in local:
        try:
            return ops.dispatch(bridge, local[name], arguments, source="agent")
        except Exception as exc:  # noqa: BLE001 - the model gets to see and recover
            return {"error": "%s: %s" % (type(exc).__name__, exc)}

    if remote and name in remote:
        server, tool = remote[name]
        try:
            return server.call(tool, arguments)
        except Exception as exc:  # noqa: BLE001
            return {"error": "%s: %s" % (type(exc).__name__, exc), "server": server.name}

    return {"error": "unknown tool %r" % name}
