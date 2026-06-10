"""
Multi-provider LLM management with auto-probing and failover.

Supports any OpenAI-compatible API endpoint (OpenAI, DeepSeek, OpenRouter, etc.).
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import List, Optional, Any

from agents import (
    Agent,
    Runner,
    RunConfig,
    ModelProvider,
    Model,
    OpenAIChatCompletionsModel,
    set_tracing_disabled,
)
from openai import AsyncOpenAI
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential
from openai import APIConnectionError, RateLimitError, APIStatusError

from codeact.config import CodeActConfig
from codeact.logger import logger


def _default_retry(func):
    """Default retry strategy for LLM calls."""
    return retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=lambda e: isinstance(e, (APIConnectionError, RateLimitError, APIStatusError)),
        reraise=True,
    )(func)


@dataclass
class ProviderConfig:
    """Configuration for a single LLM provider."""

    name: str
    api_key: str
    base_url: str
    model: str
    fast_model: str
    slow_model: str


@dataclass
class ProbeResult:
    """Result of a provider health probe."""

    provider_name: str
    success: bool
    ttft_ms: float = -1.0
    error: str = ""


class LLMProvider:
    """Wraps one API endpoint with its own AsyncOpenAI client."""

    def __init__(self, config: ProviderConfig):
        self.config = config
        self._client = AsyncOpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
            http_client=httpx.AsyncClient(
                timeout=httpx.Timeout(60.0, connect=10.0),
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=100),
            ),
        )
        self._healthy = True
        self._consecutive_failures = 0
        set_tracing_disabled(disabled=True)

    @property
    def name(self) -> str:
        return self.config.name

    @property
    def healthy(self) -> bool:
        return self._healthy

    def mark_failure(self):
        self._consecutive_failures += 1
        if self._consecutive_failures >= 3:
            self._healthy = False
            logger.warning("Provider %s marked unhealthy after 3 failures", self.name)

    def mark_success(self):
        self._consecutive_failures = 0
        self._healthy = True

    def get_model(self, model_name: str | None = None) -> Model:
        return OpenAIChatCompletionsModel(
            model=model_name or self.config.model,
            openai_client=self._client,
        )

    async def probe(self, timeout: float = 10.0) -> ProbeResult:
        """Send a cheap request to measure TTFT (time to first token)."""
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "messages": [{"role": "user", "content": "hi"}],
            "max_tokens": 5,
            "stream": True,
        }
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as resp:
                    if resp.status_code != 200:
                        body = await resp.aread()
                        return ProbeResult(
                            self.name,
                            False,
                            -1,
                            f"HTTP {resp.status_code}: {body.decode()[:100]}",
                        )
                    async for _ in resp.aiter_text():
                        break  # first chunk received
            ttft = (time.perf_counter() - start) * 1000
            return ProbeResult(self.name, True, ttft)
        except asyncio.TimeoutError:
            return ProbeResult(self.name, False, -1, "probe timeout")
        except Exception as e:
            err_msg = f"{type(e).__name__}: {repr(e)}"
            if e.__cause__:
                err_msg += f" | cause: {type(e.__cause__).__name__}: {repr(e.__cause__)}"
            return ProbeResult(self.name, False, -1, err_msg[:250])


class LLMService:
    """Manages multiple LLM providers with auto-probing and failover."""

    def __init__(self, configs: Optional[List[ProviderConfig]] = None):
        self._providers: List[LLMProvider] = []
        self._current_idx = 0

        if configs:
            for cfg in configs:
                self._providers.append(LLMProvider(cfg))

        if not self._providers:
            # Try to auto-configure from environment
            cfg = CodeActConfig.from_env()
            if cfg.api_key:
                self._providers.append(
                    LLMProvider(
                        ProviderConfig(
                            name=cfg.provider_name,
                            api_key=cfg.api_key,
                            base_url=cfg.base_url,
                            model=cfg.model,
                            fast_model=cfg.fast_model or cfg.model,
                            slow_model=cfg.slow_model or cfg.model,
                        )
                    )
                )

        if not self._providers:
            raise RuntimeError(
                "No LLM providers configured. Set CODEACT_API_KEY or pass configs explicitly."
            )

    @classmethod
    def from_config(cls, config: CodeActConfig) -> "LLMService":
        """Create an LLMService from a CodeActConfig."""
        return cls(
            [
                ProviderConfig(
                    name=config.provider_name,
                    api_key=config.api_key,
                    base_url=config.base_url,
                    model=config.model,
                    fast_model=config.fast_model or config.model,
                    slow_model=config.slow_model or config.model,
                )
            ]
        )

    async def probe_and_select(self):
        """Probe all providers at startup and select the fastest healthy one."""
        logger.info("Probing %d provider(s)", len(self._providers))
        results = await asyncio.gather(*[p.probe() for p in self._providers])

        sorted_results = sorted(
            results, key=lambda r: (not r.success, r.ttft_ms if r.success else float("inf"))
        )

        for r in sorted_results:
            if r.success:
                logger.info(
                    "Provider %s OK (TTFT: %.1fms)", r.provider_name, r.ttft_ms
                )
            else:
                logger.warning("Provider %s failed: %s", r.provider_name, r.error)

        best = next((r for r in sorted_results if r.success), None)
        if best:
            self._current_idx = next(
                i for i, p in enumerate(self._providers) if p.name == best.provider_name
            )
            logger.info("Selected provider: %s", best.provider_name)
        else:
            logger.warning("All providers failed, falling back to %s", self._providers[0].name)
            self._current_idx = 0

    @property
    def _current(self) -> LLMProvider:
        return self._providers[self._current_idx]

    def _try_next_provider(self):
        """Rotate to next healthy provider."""
        original = self._current_idx
        for _ in range(len(self._providers)):
            self._current_idx = (self._current_idx + 1) % len(self._providers)
            if self._current.healthy:
                logger.info("Switched to provider: %s", self._current.name)
                return
        self._current_idx = original
        logger.error("All providers unhealthy, staying on %s", self._current.name)

    def get_run_config(self) -> RunConfig:
        return RunConfig(model_provider=self._current)

    def get_model(self, model_name: str | None = None) -> Model:
        return self._current.get_model(model_name)

    def get_fast_model(self) -> Model:
        return self._current.get_model(self._current.config.fast_model)

    def get_slow_model(self) -> Model:
        return self._current.get_model(self._current.config.slow_model)

    async def _run_with_failover(self, coro_factory, description: str = "LLM call"):
        """Execute a coroutine with automatic provider failover."""
        for attempt in range(len(self._providers)):
            provider = self._current
            try:
                t0 = time.perf_counter()
                result = await coro_factory(provider)
                elapsed = round((time.perf_counter() - t0) * 1000, 1)
                provider.mark_success()
                logger.info(
                    "%s OK on %s (%.1fms, attempt %d)",
                    description, provider.name, elapsed, attempt + 1,
                )
                return result
            except asyncio.TimeoutError:
                provider.mark_failure()
                logger.warning(
                    "%s timeout on %s (attempt %d)",
                    description, provider.name, attempt + 1,
                )
                self._try_next_provider()
            except Exception as e:
                err_str = str(e).lower()
                if "timeout" in err_str or "connection" in err_str or "read" in err_str:
                    provider.mark_failure()
                    logger.warning(
                        "%s network error on %s: %s (attempt %d)",
                        description, provider.name, err_str[:120], attempt + 1,
                    )
                    self._try_next_provider()
                else:
                    logger.error(
                        "%s error on %s: %s", description, provider.name, str(e)[:200]
                    )
                    raise

        raise RuntimeError(f"{description} failed on all providers")

    async def run_agent(
        self,
        agent: Agent,
        user_query: str,
        run_config: RunConfig = None,
        max_turns: int = 15,
    ) -> str:
        """Run an agent with user query (with failover)."""
        t0 = time.perf_counter()
        logger.info("Running agent %s (max_turns=%d)", agent.name, max_turns)

        async def _call(provider: LLMProvider):
            rc = run_config or self.get_run_config()
            result = await _default_retry(Runner.run)(
                agent, user_query, run_config=rc, max_turns=max_turns
            )
            return result

        try:
            result = await self._run_with_failover(_call, f"Agent {agent.name}")
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            logger.info(
                "Agent %s done (%.1fms, output_len=%d)",
                agent.name, elapsed, len(result.final_output or ""),
            )
            return result.final_output or ""
        except Exception as e:
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            logger.error("Agent %s failed (%.1fms): %s", agent.name, elapsed, str(e)[:200])
            raise

    async def run_agent_stream(
        self,
        agent: Agent,
        user_query: str,
        run_config: RunConfig = None,
        max_turns: int = 15,
    ):
        """Run agent with native streaming output.

        Yields events as dicts: {"event": "token", "data": "..."} etc.
        """
        from codeact.chart import extract_svg_charts, strip_charts
        import json

        t0 = time.perf_counter()
        logger.info("Streaming agent %s (max_turns=%d)", agent.name, max_turns)

        try:
            rc = run_config or self.get_run_config()
            result = Runner.run_streamed(agent, user_query, run_config=rc, max_turns=max_turns)
            turn_count = 0

            async for event in result.stream_events():
                if event.type == "run_item_stream_event":
                    item = event.item
                    if item.type == "tool_call_item":
                        turn_count += 1
                        logger.info(
                            "Tool call: %s (turn %d)", item.raw_item.name, turn_count
                        )
                        yield {"event": "tool_call", "data": item.raw_item.name}
                    elif item.type == "tool_call_output_item":
                        output = item.output
                        if isinstance(output, list):
                            texts = [part.text for part in output if hasattr(part, "text")]
                            full_text = " ".join(texts)
                        else:
                            full_text = str(output)
                        text_out = strip_charts(full_text)[:200]
                        yield {"event": "tool_output", "data": text_out}
                    elif item.type == "message_output_item":
                        if hasattr(item, "raw_item") and hasattr(item.raw_item, "content"):
                            for block in item.raw_item.content:
                                if hasattr(block, "text") and block.text:
                                    text = block.text
                                    for chart in extract_svg_charts(text):
                                        yield {
                                            "event": "chart",
                                            "data": json.dumps(chart, ensure_ascii=False),
                                        }
                                    clean = strip_charts(text)
                                    for i in range(0, len(clean), 60):
                                        yield {"event": "token", "data": clean[i : i + 60]}
                elif event.type == "raw_model_event":
                    if hasattr(event.data, "delta") and event.data.delta:
                        yield {"event": "token", "data": event.data.delta}

            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            logger.info("Stream done (%.1fms, turns=%d)", elapsed, turn_count)
            yield {"event": "done", "data": ""}
        except Exception as e:
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            logger.error("Stream failed (%.1fms): %s", elapsed, str(e)[:200])
            yield {"event": "error", "data": str(e)}
