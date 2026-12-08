"""Command-line interface.

    python -m linguaagent.cli "what does resilient mean?"   # one request
    python -m linguaagent.cli                                # interactive chat
    python -m linguaagent.cli --no-tools "hello"             # plain chat without tools
"""
from __future__ import annotations

import sys
from typing import Any

from .agent import ToolCallRecord, run_agent
from .config import get_settings
from .errors import LinguaAgentError
from .llm_client import LLMClient
from .tool_log import ToolLogger
from .validation import validate_user_message


def ask(client: LLMClient, message: str) -> str:
    """Plain chat without tools: validate the message, call the model, return the text."""
    cleaned = validate_user_message(message)
    return client.chat([{"role": "user", "content": cleaned}])


def _print_tool_call(record: ToolCallRecord) -> None:
    print(f"  [tool] {record.summary()}")


def answer(client: LLMClient, message: str, history: list[dict[str, Any]], use_tools: bool) -> str:
    if not use_tools:
        return ask(client, message)
    return run_agent(
        client, message, history=history, on_tool_call=_print_tool_call, logger=ToolLogger()
    ).answer


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    use_tools = True
    if args and args[0] == "--no-tools":
        use_tools, args = False, args[1:]
    history: list[dict[str, Any]] = []
    try:
        client = LLMClient(get_settings())
        if args:
            print(answer(client, " ".join(args), history, use_tools))
            return 0
        print("LinguaAgent. Type a question, or 'exit' to quit.")
        while True:
            try:
                line = input("> ")
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if line.strip().lower() in {"exit", "quit"}:
                return 0
            try:
                print(answer(client, line, history, use_tools))
            except LinguaAgentError as exc:
                print(f"Error: {exc}")
            except KeyboardInterrupt:
                print("\nCancelled. You can ask something else.")
            except Exception as exc:  # a bug in one request must not end the whole chat
                print(f"Unexpected error ({exc.__class__.__name__}). The chat is still running.")
    except LinguaAgentError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Unexpected error ({exc.__class__.__name__}).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
