"""
High-level CodeAct agent builder.

Provides a convenient API for creating and running CodeAct agents
without directly dealing with the OpenAI Agents SDK internals.
"""

from __future__ import annotations

from typing import Optional, List, Any, AsyncGenerator

from agents import Agent

from codeact.config import CodeActConfig
from codeact.provider import LLMService
from codeact.executor import ExecPythonTool, build_sqlite_preamble
from codeact.runner import AgentRunner
from codeact.logger import logger


class CodeActAgent:
    """A high-level CodeAct agent.

    Example:
        ```python
        import asyncio
        from codeact import CodeActAgent, CodeActConfig

        config = CodeActConfig(
            api_key="sk-...",
            model="gpt-4o",
        )

        agent = CodeActAgent(
            config=config,
            instructions="You are a data analyst. Use exec_python to query the database.",
            preamble=build_sqlite_preamble("/path/to/db.sqlite"),
        )

        async def main():
            reply = await agent.chat("What are the top 10 products by sales?")
            print(reply)

        asyncio.run(main())
        ```
    """

    def __init__(
        self,
        config: CodeActConfig,
        instructions: str,
        preamble: str = "",
        tools: Optional[List[Any]] = None,
        name: str = "CodeActAgent",
    ):
        self.config = config
        self.instructions = instructions
        self.name = name

        # Set up LLM service
        self._llm = LLMService.from_config(config)

        # Set up executor
        self._executor = ExecPythonTool(
            preamble=preamble,
            project_root=str(Path.cwd()),
            config=config,
        )

        # Build tool list: exec_python + any user-provided tools
        self._tools = [self._executor.get_tool()]
        if tools:
            self._tools.extend(tools)

        # Set up runner
        self._runner = AgentRunner(
            llm_service=self._llm,
            provider_name=config.provider_name,
        )

        # Create the underlying SDK agent (lazily, when first used)
        self._agent: Optional[Agent] = None

    def _ensure_agent(self) -> Agent:
        if self._agent is None:
            self._agent = Agent(
                name=self.name,
                instructions=self.instructions,
                tools=self._tools,
                model=self._llm.get_slow_model(),
            )
        return self._agent

    async def chat(self, message: str, max_turns: Optional[int] = None) -> str:
        """Run a non-streaming chat and return the final text reply.

        Chart markers (<<<CHART:...>>>) are stripped from the output.
        """
        agent = self._ensure_agent()
        turns = max_turns or self.config.max_turns
        from codeact.chart import strip_charts

        raw = await self._runner.run(
            agent, message, run_config=self._llm.get_run_config(), max_turns=turns
        )
        return strip_charts(raw)

    async def chat_stream(
        self, message: str, max_turns: Optional[int] = None
    ) -> AsyncGenerator[dict, None]:
        """Run a streaming chat and yield events.

        Yields dicts like:
            {"event": "token", "data": "..."}
            {"event": "chart", "data": '{"type":"bar",...}'}
            {"event": "tool_call", "data": "exec_python"}
            {"event": "done", "data": ""}
        """
        agent = self._ensure_agent()
        turns = max_turns or self.config.max_turns
        async for event in self._runner.run_streamed(
            agent, message, run_config=self._llm.get_run_config(), max_turns=turns
        ):
            yield event

    async def probe(self):
        """Probe the LLM provider and select the best one."""
        await self._llm.probe_and_select()


from pathlib import Path
