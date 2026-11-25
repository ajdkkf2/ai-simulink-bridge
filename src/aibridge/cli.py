"""Command line front end: one-shot runs, daemon control, and op invocation."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict

from . import __version__, client, config, core, ops


def _force_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _parse_args(raw: str, path: str) -> Dict[str, Any]:
    if path:
        # utf-8-sig: PowerShell's `Set-Content -Encoding utf8` adds a BOM
        try:
            return json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except OSError as exc:
            raise SystemExit("cannot read %s: %s" % (path, exc))
        except json.JSONDecodeError as exc:
            raise SystemExit("%s is not valid JSON: %s" % (path, exc))
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit("--json is not valid JSON: %s" % exc)
    if not isinstance(value, dict):
        raise SystemExit("--json must be a JSON object")
    return value


def _emit(payload: Any) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def main(argv=None) -> int:
    _force_utf8()
    parser = argparse.ArgumentParser(
        prog="aibridge",
        description="AI <-> MATLAB/Simulink bridge (%s)" % __version__)
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="run the daemon in the foreground")
    p_serve.add_argument("--port", type=int, default=config.DEFAULT_PORT)
    p_serve.add_argument("--model", default=None)

    p_up = sub.add_parser("up", help="start a detached daemon and wait for it")
    p_up.add_argument("--port", type=int, default=config.DEFAULT_PORT)

    sub.add_parser("down", help="stop the daemon")
    sub.add_parser("status", help="show daemon status (no MATLAB start)")
    sub.add_parser("ops", help="list available operations")
    sub.add_parser("path", help="print the project paths used by the bridge")

    for name, help_text in (("call", "call an operation through the daemon"),
                            ("run", "call an operation in a one-shot process")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("op", help="operation name, e.g. ping / model.open / run.case / compare")
        p.add_argument("--json", default="", help='arguments as JSON, e.g. \'{"alpha":30}\'')
        p.add_argument("--file", default="", help="read arguments from a JSON file")
        p.add_argument("--timeout", type=float, default=1200.0)
        if name == "call":
            p.add_argument("--port", type=int, default=None)

    sub.add_parser("mcp", help="serve the MCP stdio front end (used by MCP clients)")

    p_web = sub.add_parser("webui", help="open the local web console in a browser")
    p_web.add_argument("--port", type=int, default=8770)
    p_web.add_argument("--no-browser", action="store_true")
    p_web.add_argument("--model", default=None)

    args = parser.parse_args(argv)

    if args.command == "serve":
        from .server import serve
        model = Path(args.model) if args.model else None
        return serve(port=args.port, model_path=model)

    if args.command == "up":
        info = client.start(port=args.port)
        _emit({"ok": True, "daemon": info})
        return 0

    if args.command == "down":
        _emit({"ok": True, "stopped": client.shutdown()})
        return 0

    if args.command == "status":
        try:
            _emit({"ok": True, "daemon": client.status()})
            return 0
        except Exception as exc:
            _emit({"ok": False, "daemon": None, "error": str(exc)})
            return 1

    if args.command == "ops":
        _emit({"ops": [{"name": o.name, "summary": o.summary, "args": o.schema}
                       for o in ops.OPS.values()]})
        return 0

    if args.command == "path":
        _emit({"root": str(config.ROOT), "model": str(config.DEFAULT_MODEL),
               "results": str(config.RESULTS_DIR), "trace": str(config.TRACE_FILE)})
        return 0

    if args.command == "mcp":
        from .mcp_server import main as mcp_main
        return mcp_main()

    if args.command == "webui":
        from .webui import serve as serve_webui
        return serve_webui(port=args.port, open_browser=not args.no_browser,
                           model_path=Path(args.model) if args.model else None)

    if args.command in ("call", "run"):
        try:
            op_args = _parse_args(args.json, args.file)
        except SystemExit as exc:
            print(str(exc), file=sys.stderr)
            return 2
        try:
            if args.command == "call":
                result = client.call(args.op, op_args, timeout=args.timeout, port=args.port)
            else:
                bridge = core.Bridge()
                try:
                    result = ops.dispatch(bridge, args.op, op_args, source="cli-run")
                finally:
                    bridge.close()
            _emit({"ok": True, "result": result})
            return 0
        except Exception as exc:
            _emit({"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})
            return 1

    parser.print_help()
    return 2
