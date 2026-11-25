"""CLI: python -m aibridge.agent "跑 α=30/60/90 并给出对比"

Examples
--------
    # real API (DeepSeek by default; any OpenAI-compatible endpoint works)
    $env:AIBRIDGE_LLM_API_KEY = "sk-..."
    python -m aibridge.agent "用三相全控桥跑 α=30/45/60，和理论值对比"

    # OpenAI
    python -m aibridge.agent "..." --base-url https://api.openai.com --model gpt-4.1

    # no key, just prove the tool loop works
    python -m aibridge.agent --scripted
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .. import config
from ..core import Bridge
from .llm import ChatClient, LlmError
from .loop import ScriptedClient, demo_script, run_agent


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
    parser.add_argument("--scripted", action="store_true", help="不用 API，回放固定脚本验证工具链路")
    parser.add_argument("--quiet", action="store_true", help="只打印最终结论")
    args = parser.parse_args(argv)

    system_prompt = None
    skill_path = Path(args.skill) if args.skill else (config.ROOT / "skill" / "SKILL.md")
    if skill_path.is_file() and not args.scripted:
        # progressive disclosure: the skill text is the operating manual
        system_prompt = skill_path.read_text(encoding="utf-8")

    if args.scripted:
        client = ScriptedClient(demo_script())
        task = args.task or "演示：α=90° 的理论值是多少"
    else:
        if not args.task:
            parser.error("需要给出任务描述（或用 --scripted 演示）")
        client = ChatClient(base_url=args.base_url, api_key=args.api_key, model=args.model)
        task = args.task

    bridge = Bridge()
    try:
        result = run_agent(task, client, bridge, max_steps=args.max_steps,
                          verbose=not args.quiet, system_prompt=system_prompt)
    except LlmError as exc:
        print("\n[LLM error] %s" % exc, file=sys.stderr)
        print("提示：设置 AIBRIDGE_LLM_API_KEY，或先用 --scripted 验证工具链路。", file=sys.stderr)
        return 2
    finally:
        bridge.close()

    if not args.quiet and result["answer"]:
        print("\n=== 结论 ===\n" + result["answer"].strip())
    print("\n工具调用轮数: %d" % result["steps"])
    return 0 if result["answer"] else 1


if __name__ == "__main__":
    sys.exit(main())
