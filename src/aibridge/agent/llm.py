"""Minimal OpenAI-compatible chat client (tool calling included)."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional


class LlmError(RuntimeError):
    """The LLM endpoint returned an error or an unusable payload."""


class ChatClient:
    """Calls POST {base_url}/chat/completions and returns the assistant message.

    Environment fallbacks (so a shell export is enough to run the agent):
        AIBRIDGE_LLM_BASE_URL   default https://api.deepseek.com
        AIBRIDGE_LLM_API_KEY    also reads OPENAI_API_KEY / DEEPSEEK_API_KEY
        AIBRIDGE_LLM_MODEL      default deepseek-chat
    """

    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None,
                 model: Optional[str] = None, timeout: float = 180.0,
                 temperature: float = 0.0):
        self.base_url = (base_url or os.environ.get("AIBRIDGE_LLM_BASE_URL")
                         or "https://api.deepseek.com").rstrip("/")
        self.api_key = (api_key or os.environ.get("AIBRIDGE_LLM_API_KEY")
                        or os.environ.get("OPENAI_API_KEY")
                        or os.environ.get("DEEPSEEK_API_KEY"))
        self.model = model or os.environ.get("AIBRIDGE_LLM_MODEL") or "deepseek-chat"
        self.timeout = timeout
        self.temperature = temperature

    # ------------------------------------------------------------------ helpers
    @property
    def endpoint(self) -> str:
        # accept both "https://api.deepseek.com" and ".../v1"
        base = self.base_url
        if base.endswith("/chat/completions"):
            return base
        if not base.endswith("/v1") and "api.openai.com" in base:
            base = base + "/v1"
        return base + "/chat/completions"

    def _post(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self.api_key:
            raise LlmError(
                "no API key: set AIBRIDGE_LLM_API_KEY (or OPENAI_API_KEY / DEEPSEEK_API_KEY)")
        request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + self.api_key},
            method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:500]
            raise LlmError("HTTP %s from %s: %s" % (exc.code, self.endpoint, body)) from exc
        except urllib.error.URLError as exc:
            raise LlmError("cannot reach %s: %s" % (self.endpoint, exc.reason)) from exc
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LlmError("endpoint did not return JSON: %s" % raw[:300]) from exc
        if "error" in data:
            raise LlmError("endpoint error: %s" % json.dumps(data["error"])[:300])
        return data

    # --------------------------------------------------------------------- chat
    def chat(self, messages: List[Dict[str, Any]],
             tools: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        data = self._post(payload)
        try:
            return data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmError("unexpected payload: %s" % json.dumps(data)[:300]) from exc
