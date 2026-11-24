"""aibridge - a minimal, self-written bridge between an AI agent and MATLAB/Simulink.

Layers
------
    AI model (cloud)  ->  agent (local)  ->  aibridge (this package)  ->  MATLAB engine
                                              |-- ops.py      semantic simulation tools
                                              |-- server.py   local daemon (TCP, JSON lines)
                                              |-- cli.py      one-shot CLI + daemon client
                                              |-- mcp_server.py  MCP stdio front end

The AI never touches a block path directly: it asks for "alpha = 30 degrees" and
gets back metrics plus a waveform CSV. Everything crossing the language boundary
is JSON, every call is appended to logs/trace.jsonl.
"""

__version__ = "1.0.0"
