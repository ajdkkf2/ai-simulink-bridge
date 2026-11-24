"""Launcher for MCP clients: makes `import aibridge` work without relying on cwd.

MCP hosts spawn the server with an arbitrary working directory, so the package
root is put on sys.path explicitly and AIBRIDGE_HOME points at the repository
(this is what config._detect_root() prefers). Point the MCP client at:

    <repo>/.venv/Scripts/python.exe   <repo>/scripts/mcp_launch.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("AIBRIDGE_HOME", str(ROOT))

from aibridge.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
