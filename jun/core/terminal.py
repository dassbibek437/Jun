"""Interactive terminal conversation built on the real assistant core."""

from __future__ import annotations

from collections.abc import Callable

from jun.core.assistant import Assistant, AssistantError


def run_terminal_chat(
    assistant: Assistant,
    *,
    input_fn: Callable[[str], str] = input,
    write: Callable[[str], None] | None = None,
) -> int:
    """Run a streaming text chat until the user exits.

    ``/clear`` resets conversation context; ``exit``, ``quit``, ``/exit``, and
    ``/quit`` leave the chat. Model errors are reported without a traceback.
    """

    output = write or (lambda text: print(text, end="", flush=True))
    output("JUN terminal chat. Type 'exit' to quit or '/clear' to reset context.\n")
    while True:
        try:
            user_text = input_fn("You: ")
        except (EOFError, KeyboardInterrupt):
            output("\nGoodbye.\n")
            return 0
        command = user_text.strip().lower()
        if command in {"exit", "quit", "/exit", "/quit"}:
            output("Goodbye.\n")
            return 0
        if not command:
            continue
        if command == "/clear":
            assistant.reset()
            output("Conversation cleared.\n")
            continue
        started = False
        try:
            output("JUN: ")
            started = True
            for chunk in assistant.stream_response(user_text):
                output(chunk)
            output("\n")
        except AssistantError as exc:
            output(f"\nJUN error: {exc}\n" if started else f"JUN error: {exc}\n")
        except KeyboardInterrupt:
            output("\nResponse interrupted.\n")
