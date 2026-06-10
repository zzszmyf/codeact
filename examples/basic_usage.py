"""
Basic usage example for CodeAct.

This example shows how to create a simple CodeAct agent that can
execute Python code to answer questions.

Prerequisites:
    export CODEACT_API_KEY="sk-..."
    export CODEACT_MODEL="gpt-4o"

Run:
    python examples/basic_usage.py
"""

import asyncio
import os

from codeact import CodeActAgent, CodeActConfig


# Simple preamble with no database — just basic Python helpers
BASIC_PREAMBLE = """
import math
import json
import statistics

def calc(expr):
    \"\"\"Safely evaluate a simple math expression.\"\"\"
    allowed = {"math": math, "statistics": statistics, "json": json}
    return eval(expr, {"__builtins__": {}}, allowed)

# ── User code starts here ──
"""


async def main():
    config = CodeActConfig.from_env()

    agent = CodeActAgent(
        config=config,
        instructions="""You are a helpful math assistant.
Use exec_python to write and execute Python code.
Always show your work with code, then give a clear final answer.
""",
        preamble=BASIC_PREAMBLE,
        name="MathAgent",
    )

    # Probe the provider (optional, for multi-provider setups)
    await agent.probe()

    # Ask a question
    question = "What is the sum of the first 100 prime numbers?"
    print(f"User: {question}\n")

    reply = await agent.chat(question)
    print(f"Agent: {reply}\n")

    # Streaming example
    question2 = "Calculate the standard deviation of [12, 15, 18, 21, 24]"
    print(f"User: {question2}")
    print("Agent (streaming): ", end="", flush=True)

    async for event in agent.chat_stream(question2):
        if event["event"] == "token":
            print(event["data"], end="", flush=True)
        elif event["event"] == "done":
            print("\n")
        elif event["event"] == "tool_call":
            print(f"\n[Tool: {event['data']}]\n", end="", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
