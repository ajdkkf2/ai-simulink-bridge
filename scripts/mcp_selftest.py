"""Standalone MCP client test: handshake, tools/list, then a tool call.

Proves the MCP front end works without touching any MCP host application:
    .venv\\Scripts\\python.exe scripts\\mcp_selftest.py [--with-matlab]
"""
import json
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = ROOT / ".venv" / "Scripts" / "python.exe"
WITH_MATLAB = "--with-matlab" in sys.argv


def main() -> int:
    proc = subprocess.Popen(
        [str(PY), "-m", "aibridge", "mcp"], cwd=str(ROOT),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", bufsize=1)
    watchdog = threading.Timer(600, proc.kill)
    watchdog.daemon = True
    watchdog.start()
    failures = []

    def rpc(message: dict):
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("server closed the pipe")
        return json.loads(line)

    def check(name, condition, detail=""):
        print(("  [PASS] " if condition else "  [FAIL] ") + name + (("  " + detail) if detail and not condition else ""))
        if not condition:
            failures.append(name)

    # 1. initialize
    init = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                           "clientInfo": {"name": "selftest", "version": "0"}}})
    check("initialize", init.get("result", {}).get("protocolVersion") == "2024-11-05",
          json.dumps(init)[:200])
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
    proc.stdin.flush()

    # 2. tools/list
    tools = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [t["name"] for t in tools.get("result", {}).get("tools", [])]
    check("tools/list", len(names) >= 8 and "aib_run_case" in names, str(names))
    print("         tools:", ", ".join(names))

    # 3. a fast tool (no MATLAB needed)
    res = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
               "params": {"name": "aib_ops_list", "arguments": {}}})
    text = res.get("result", {}).get("content", [{}])[0].get("text", "")
    check("tools/call aib_ops_list", not res.get("result", {}).get("isError", True), text[:200])

    # 4. the real connectivity check (starts MATLAB, ~15 s)
    if WITH_MATLAB:
        res = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                   "params": {"name": "aib_ping", "arguments": {}}})
        payload = json.loads(res["result"]["content"][0]["text"])
        check("tools/call aib_ping", payload.get("engineStarted") is True, json.dumps(payload)[:300])
        print("         matlab:", payload.get("matlabVersion"))

    proc.stdin.close()
    proc.wait(timeout=60)
    watchdog.cancel()
    err = proc.stderr.read()
    if failures:
        print("\nFAILED:", ", ".join(failures))
        print(err[-2000:])
        return 1
    print("\nMCP SELFTEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
