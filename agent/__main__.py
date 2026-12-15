"""Command line for the Risk Builder agent.

`python -m agent mcp` serves the tools.
`python -m agent run "..."` asks the local Ollama model to carry out one instruction.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

from agent.chat import CHAT_PORT, serve
from agent.mcp_server import main as serve_mcp
from agent.ollama import OllamaError
from agent.runner import run_instruction


def main() -> None:
    parser = argparse.ArgumentParser(prog="agent", description="Drive Risk Builder with a local Ollama model.")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("mcp", help="Serve SOD, matrix, and assessment tools over MCP stdio.")

    run = commands.add_parser("run", help="Ask Ollama to carry out one instruction against the backend.")
    run.add_argument("instruction", help="What the model should do with the Risk Builder backend.")
    run.add_argument("--model", help="Ollama model name. Defaults to OLLAMA_MODEL or llama3.2.")
    run.add_argument("--max-steps", type=int, default=12, help="Maximum tool calls for this instruction.")

    chat = commands.add_parser("chat", help="Serve the agent chat page.")
    chat.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("AGENT_CHAT_PORT", str(CHAT_PORT))),
        help=f"Page port. Defaults to {CHAT_PORT}.",
    )

    args = parser.parse_args()
    if args.command == "mcp":
        serve_mcp()
        return
    if args.command == "chat":
        serve(args.port)
        return

    try:
        result = asyncio.run(
            run_instruction(args.instruction, model=args.model, max_steps=args.max_steps)
        )
    except OllamaError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc

    for step in result.steps:
        print(
            f"{step['tool']} {json.dumps(step['arguments'], ensure_ascii=False)}",
            file=sys.stderr,
        )
    print(result.reply)


if __name__ == "__main__":
    main()
