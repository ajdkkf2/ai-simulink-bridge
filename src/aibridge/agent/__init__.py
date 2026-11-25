"""A small built-in agent: talk to any OpenAI-compatible LLM API and let it drive the bridge.

No SDK, no framework - just HTTP + the tool schemas generated from `aibridge.ops`,
so the same code works with DeepSeek, OpenAI, Qwen/DashScope, Moonshot, or a local
vLLM/Ollama server that speaks the OpenAI chat-completions protocol.
"""

from .llm import ChatClient
from .loop import ScriptedClient, run_agent
from .tools import build_tools, dispatch_tool

__all__ = ["ChatClient", "ScriptedClient", "run_agent", "build_tools", "dispatch_tool"]
