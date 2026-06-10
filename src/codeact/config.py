"""Configuration for CodeAct agents."""

from dataclasses import dataclass, field
from typing import Optional, Callable, Any

from codeact.logger import logger, _NoOpLogger


@dataclass
class CodeActConfig:
    """Configuration for a CodeAct agent setup.

    Attributes:
        provider_name: LLM provider identifier (e.g., "openai", "deepseek")
        api_key: API key for the LLM provider
        base_url: Base URL for the LLM API
        model: Default model name
        fast_model: Model for fast/intent tasks (defaults to model)
        slow_model: Model for slow/analysis tasks (defaults to model)
        max_turns: Maximum number of agent turns (default: 40)
        exec_timeout: Timeout for exec_python in seconds (default: 30)
        exec_max_stdout: Max stdout chars to return to LLM (default: 3000)
        exec_max_stderr: Max stderr chars to return to LLM (default: 1000)
        custom_logger: Optional custom logger instance
    """

    provider_name: str = "openai"
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o"
    fast_model: Optional[str] = None
    slow_model: Optional[str] = None
    max_turns: int = 40
    exec_timeout: int = 30
    exec_max_stdout: int = 3000
    exec_max_stderr: int = 1000
    custom_logger: Optional[Any] = None

    def __post_init__(self):
        if self.fast_model is None:
            self.fast_model = self.model
        if self.slow_model is None:
            self.slow_model = self.model

    @property
    def log(self) -> Any:
        """Return the configured logger."""
        return self.custom_logger or logger

    @classmethod
    def from_env(cls) -> "CodeActConfig":
        """Create config from environment variables."""
        import os

        return cls(
            provider_name=os.getenv("CODEACT_PROVIDER", "openai"),
            api_key=os.getenv("CODEACT_API_KEY", ""),
            base_url=os.getenv("CODEACT_BASE_URL", "https://api.openai.com/v1"),
            model=os.getenv("CODEACT_MODEL", "gpt-4o"),
            fast_model=os.getenv("CODEACT_FAST_MODEL"),
            slow_model=os.getenv("CODEACT_SLOW_MODEL"),
            max_turns=int(os.getenv("CODEACT_MAX_TURNS", "40")),
            exec_timeout=int(os.getenv("CODEACT_EXEC_TIMEOUT", "30")),
        )
