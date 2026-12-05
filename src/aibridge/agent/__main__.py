"""CLI: python -m aibridge.agent "跑 α=30/60/90 并给出对比"

Examples
--------
    # real API (DeepSeek by default; any OpenAI-compatible endpoint works)
    $env:AIBRIDGE_LLM_API_KEY = "sk-..."
    python -m aibridge.agent "用三相全控桥跑 α=30/45/60，和理论值对比"

    # OpenAI
    python -m aibridge.agent "..." --base-url https://api.openai.com --model gpt-4.1

    # borrow the Simulink Agentic Toolkit's model_edit/model_read tools
    python -m aibridge.agent "新建一个单相全控桥模型" --satk

    # any other MCP server: {"servers":[{"name","command","args"}]}
    python -m aibridge.agent "..." --mcp-config C:\\path\\servers.json

    # no key, just prove the tool loop works
    python -m aibridge.agent --scripted
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .. import config
from ..core import Bridge
from .llm import ChatClient, LlmError
from .loop import ScriptedClient, demo_script, run_agent
from .mcp_client import McpError, load_config, satk_server


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m aibridge.agent",
        description="One-shot agent: natural language -> aibridge tools -> MATLAB/Simulink")
    parser.add_argument("task", nargs="?", default=None, help="任务描述（自然语言）")
    parser.add_argument("--model", default=None, help="模型名，默认 deepseek-chat")
    parser.add_argument("--base-url", default=None, help="OpenAI 兼容端点，默认 https://api.deepseek.com")
    parser.add_argument("--api-key", default=None, help="也可用环境变量 AIBRIDGE_LLM_API_KEY")
    parser.add_argument("--max-steps", type=int, default=12, help="最多工具调用轮数")
    parser.add_argument("--skill", default=None, help="把 skill/SKILL.md 作为系统提示（可选）")
    parser.add_argument("--mcp-config", default=None,
                        help='额外 MCP 服务器配置：{"servers":[{"name","command","args"}]}')
    parser.add_argument("--satk", action="store_true",
                        help="接入 MathWorks Simulink Agentic Toolkit（model_edit 等 9 个工具）")
    parser.add_argument("--list-tools", action="store_true", help="只打印可用工具后退出")
    parser.add_argument("--scripted", action="store_true", help="不用 API，回放固定脚本验证工具链路")
    parser.add_argument("--verify", action="store_true",
                        help="验证闸门：没跑出 aib_sim_verify ok=true 就不接受结论")
    parser.add_argument("--quiet", action="store_true", help="只打印最终结论")
    parser.add_argument("--check-llm", action="store_true",
                        help="只验证 API Key 与端点（发一条极短请求），不启动 MATLAB")
    args = parser.parse_args(argv)

    if args.check_llm:
        return _check_llm(args)

    system_prompt = None
    skill_path = Path(args.skill) if args.skill else (config.ROOT / "skill" / "SKILL.md")
    if skill_path.is_file() and not args.scripted:
        system_prompt = skill_path.read_text(encoding="utf-8")

    servers = []
    try:
        if args.satk:
            servers.append(satk_server())
        if args.mcp_config:
            servers.extend(load_config(args.mcp_config))
        for server in servers:
            server.start()
    except McpError as exc:
        print("[MCP error] %s" % exc, file=sys.stderr)
        for server in servers:
            server.close()
        return 2

    if args.list_tools:
        from .tools import build_tools
        specs, _, remote = build_tools(servers)
        for spec in specs:
            mark = "mcp" if spec["function"]["name"] in remote else "aib"
            print("[%s] %s" % (mark, spec["function"]["name"]))
        for server in servers:
            server.close()
        return 0

    if args.scripted:
        kind = "build" if (args.task or "").strip().lower() in ("build", "建模型", "建模") else "sweep"
        client = ScriptedClient(demo_script(kind=kind))
        task = args.task or "演示：先查库再按 spec 建一个三相全控桥并验证"
    else:
        if not args.task:
            parser.error("需要给出任务描述（或用 --scripted 演示）")
        client = ChatClient(base_url=args.base_url, api_key=args.api_key, model=args.model)
        task = args.task

    bridge = Bridge()
    try:
        result = run_agent(task, client, bridge, max_steps=args.max_steps,
                           verbose=not args.quiet, system_prompt=system_prompt,
                           servers=servers, require_verify=args.verify)
    except LlmError as exc:
        print("\n[LLM error] %s" % exc, file=sys.stderr)
        print("提示：设置 AIBRIDGE_LLM_API_KEY，或先用 --scripted 验证工具链路。", file=sys.stderr)
        return 2
    finally:
        bridge.close()
        for server in servers:
            server.close()

    if not args.quiet and result["answer"]:
        print("\n=== 结论 ===\n" + result["answer"].strip())
    print("\n工具调用轮数: %d" % result["steps"])
    if args.verify:
        print("验证: %s" % ("通过" if result.get("verified") else "未通过"))
    return 0 if result["answer"] and (result.get("verified", True) or not args.verify) else 1


def _check_llm(args) -> int:
    """Send one tiny request: proves the key, endpoint and model name are right."""
    import time

    client = ChatClient(base_url=args.base_url, api_key=args.api_key, model=args.model)
    print("endpoint : %s" % client.endpoint)
    print("model    : %s" % client.model)
    print("api key  : %s" % ("已设置（%d 字符）" % len(client.api_key) if client.api_key else "未设置"))
    started = time.time()
    try:
        message = client.chat([{"role": "user", "content": "只回复两个字：就绪"}])
    except LlmError as exc:
        text = str(exc)
        print("\n[失败] %s" % text, file=sys.stderr)
        if "401" in text:
            print("提示：Key 无效或已删除，去 platform.deepseek.com 的 API keys 重新生成。",
                  file=sys.stderr)
        elif "402" in text or "Insufficient Balance" in text:
            print("提示：账户余额不足，DeepSeek 需要先充值。", file=sys.stderr)
        elif "404" in text:
            print("提示：端点不对。DeepSeek 用 https://api.deepseek.com（不要加 /v1/chat）。",
                  file=sys.stderr)
        return 2
    print("\n[成功] %.1f s，回复：%s" % (time.time() - started,
                                       (message.get("content") or "").strip()[:80]))
    return 0


if __name__ == "__main__":
    sys.exit(main())