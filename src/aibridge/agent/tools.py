"""Expose the bridge operations as OpenAI function-calling tools."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Tuple

from .. import ops
from ..core import Bridge


def tool_name(op_name: str) -> str:
    """run.case -> aib_run_case (same naming as the MCP front end)."""
    return "aib_" + op_name.replace(".", "_")


def build_tools() -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
    """Return (OpenAI tool specs, {tool name -> operation name})."""
    specs: List[Dict[str, Any]] = []
    mapping: Dict[str, str] = {}
    for entry in ops.OPS.values():
        name = tool_name(entry.name)
        mapping[name] = entry.name
        specs.append({
            "type": "function",
            "function": {
                "name": name,
                "description": entry.summary,
                "parameters": entry.schema,
            },
        })
    return specs, mapping


def dispatch_tool(bridge: Bridge, mapping: Dict[str, str],
                  name: str, arguments: Any) -> Dict[str, Any]:
    """Run one tool call coming back from the model."""
    op_name = mapping.get(name)
    if op_name is None:
        return {"error": "unknown tool %r" % name}
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError as exc:
            return {"error": "arguments are not valid JSON: %s" % exc}
    if not isinstance(arguments, dict):
        return {"error": "arguments must be a JSON object"}
    try:
        return ops.dispatch(bridge, op_name, arguments, source="agent")
    except Exception as exc:  # noqa: BLE001 - the model gets to see and recover
        return {"error": "%s: %s" % (type(exc).__name__, exc)}
