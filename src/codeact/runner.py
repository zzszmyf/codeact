"""
Agent runner with provider-aware streaming strategies.

Supports two streaming modes:
  - Native streaming: real-time tokens via Runner.run_streamed()
  - Pseudo-streaming: non-streaming execution with chunked emission
    (for providers like DeepSeek that have SDK incompatibilities)
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import AsyncGenerator

from agents import Agent, Runner, RunConfig

from codeact.config import CodeActConfig
from codeact.provider import LLMService
from codeact.chart import extract_svg_charts, strip_charts, extract_png_charts
from codeact.logger import logger


class AgentRunner:
    """Runs agents with provider-aware streaming strategy.

    Args:
        llm_service: The LLMService instance to use.
        provider_name: Used to determine streaming strategy.
            If "deepseek" is in the name, pseudo-streaming is used.
    """

    def __init__(self, llm_service: LLMService, provider_name: str = ""):
        self._llm = llm_service
        self._provider = provider_name.lower()

    @property
    def use_native_stream(self) -> bool:
        """Native streaming works with OpenAI-compatible providers except DeepSeek."""
        return "deepseek" not in self._provider

    async def run(
        self,
        agent: Agent,
        query: str,
        run_config: RunConfig = None,
        max_turns: int = 15,
    ) -> str:
        """Run agent non-streaming, return final output (chart markers stripped)."""
        t0 = time.perf_counter()
        logger.info(
            "Running agent %s (max_turns=%d, prompt_len=%d)",
            agent.name, max_turns, len(query),
        )
        result = await self._llm.run_agent(
            agent, query, run_config=run_config, max_turns=max_turns
        )
        output = result or ""
        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        preview = output[:300].replace("\n", " ") if output else ""
        logger.info(
            "Agent %s done (%.1fms, output_len=%d)",
            agent.name, elapsed, len(output),
        )
        return output

    async def run_streamed(
        self,
        agent: Agent,
        query: str,
        run_config: RunConfig = None,
        max_turns: int = 15,
    ) -> AsyncGenerator[dict, None]:
        """Run agent with streaming output. Picks native or pseudo-streaming."""
        logger.info(
            "Streaming agent %s (max_turns=%d, native=%s)",
            agent.name, max_turns, self.use_native_stream,
        )
        if self.use_native_stream:
            async for event in self._native_stream(agent, query, run_config, max_turns):
                yield event
        else:
            async for event in self._pseudo_stream(agent, query, run_config, max_turns):
                yield event

    async def _native_stream(
        self,
        agent: Agent,
        query: str,
        run_config: RunConfig,
        max_turns: int,
    ) -> AsyncGenerator[dict, None]:
        """Use SDK's native streaming."""
        logger.info("Native stream: %s", agent.name)
        result = Runner.run_streamed(agent, query, run_config=run_config, max_turns=max_turns)
        async for event in result.stream_events():
            if event.type == "run_item_stream_event":
                item = event.item
                if item.type == "tool_call_item":
                    yield {"event": "status", "data": f"Calling tool: {item.raw_item.name}"}
                elif item.type == "tool_call_output_item":
                    text = self._extract_tool_text(item.output)
                    yield {"event": "status", "data": text[:120]}
                    for url in self._extract_tool_charts(item.output):
                        yield {"event": "chart", "data": url}
                elif item.type == "message_output_item":
                    for block in self._get_text_blocks(item):
                        for chart in extract_svg_charts(block):
                            yield {
                                "event": "chart",
                                "data": json.dumps(chart, ensure_ascii=False),
                            }
                        clean_block = strip_charts(block)
                        for i in range(0, len(clean_block), 60):
                            yield {"event": "token", "data": clean_block[i : i + 60]}
            elif event.type == "raw_model_event":
                if hasattr(event.data, "delta") and event.data.delta:
                    yield {"event": "token", "data": event.data.delta}
        yield {"event": "done", "data": ""}

    async def _pseudo_stream(
        self,
        agent: Agent,
        query: str,
        run_config: RunConfig,
        max_turns: int,
    ) -> AsyncGenerator[dict, None]:
        """Run non-streaming, then emit result as pseudo-stream chunks.

        Sends heartbeat events every 15s during the blocking LLM call
        to prevent reverse-proxy idle connection timeouts.
        """
        t0 = time.perf_counter()
        task = asyncio.create_task(
            self._llm.run_agent(agent, query, run_config=run_config, max_turns=max_turns)
        )
        heartbeat_count = 0

        while not task.done():
            await asyncio.sleep(15)
            if task.done():
                break
            heartbeat_count += 1
            elapsed = int(time.perf_counter() - t0)
            yield {"event": "status", "data": f"heartbeat {heartbeat_count} ({elapsed}s)"}

        try:
            reply = task.result()
        except Exception as e:
            logger.error("Agent failed: %s", e)
            yield {"event": "error", "data": str(e)[:200]}
            yield {"event": "done", "data": ""}
            return

        # Emit SVG charts from <<<CHART:...>>> markers
        for chart in extract_svg_charts(reply):
            yield {"event": "chart", "data": json.dumps(chart, ensure_ascii=False)}

        # Emit legacy PNG charts
        emitted = set()
        for url in extract_png_charts(reply):
            if url not in emitted:
                yield {"event": "chart", "data": url}
                emitted.add(url)

        # Emit cleaned text as chunks
        clean = strip_charts(reply)
        for i in range(0, len(clean), 80):
            yield {"event": "token", "data": clean[i : i + 80]}
        yield {"event": "done", "data": ""}

    # ── helpers ──

    def _extract_tool_text(self, output) -> str:
        if isinstance(output, list):
            texts = [p.text for p in output if hasattr(p, "text")]
            full = " ".join(texts)
        else:
            full = str(output)
        return strip_charts(full)[:200]

    def _extract_tool_charts(self, output) -> list[str]:
        if isinstance(output, list):
            texts = [p.text for p in output if hasattr(p, "text")]
            full = " ".join(texts)
        else:
            full = str(output)
        return extract_png_charts(full)

    def _get_text_blocks(self, item) -> list[str]:
        blocks = []
        if hasattr(item, "raw_item") and hasattr(item.raw_item, "content"):
            for block in item.raw_item.content:
                if hasattr(block, "text") and block.text:
                    blocks.append(block.text)
        return blocks
