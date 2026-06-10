"""Shared test fixtures for CodeAct."""

import pytest
from codeact.config import CodeActConfig


@pytest.fixture
def dummy_config():
    """Return a minimal CodeActConfig for testing."""
    return CodeActConfig(
        provider_name="test",
        api_key="sk-test",
        base_url="https://api.test.com/v1",
        model="gpt-4o-mini",
        max_turns=5,
        exec_timeout=5,
    )
