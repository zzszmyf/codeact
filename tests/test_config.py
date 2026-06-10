"""Tests for CodeAct configuration."""

import os

from codeact.config import CodeActConfig


class TestCodeActConfig:
    def test_defaults(self):
        cfg = CodeActConfig()
        assert cfg.provider_name == "openai"
        assert cfg.model == "gpt-4o"
        assert cfg.max_turns == 40
        assert cfg.exec_timeout == 30

    def test_fast_slow_fallback(self):
        cfg = CodeActConfig(model="gpt-4o", fast_model=None, slow_model=None)
        assert cfg.fast_model == "gpt-4o"
        assert cfg.slow_model == "gpt-4o"

    def test_explicit_fast_slow(self):
        cfg = CodeActConfig(
            model="gpt-4o", fast_model="gpt-4o-mini", slow_model="gpt-4o"
        )
        assert cfg.fast_model == "gpt-4o-mini"
        assert cfg.slow_model == "gpt-4o"

    def test_from_env(self, monkeypatch):
        monkeypatch.setenv("CODEACT_PROVIDER", "deepseek")
        monkeypatch.setenv("CODEACT_API_KEY", "sk-test")
        monkeypatch.setenv("CODEACT_BASE_URL", "https://api.deepseek.com")
        monkeypatch.setenv("CODEACT_MODEL", "deepseek-chat")
        monkeypatch.setenv("CODEACT_MAX_TURNS", "20")

        cfg = CodeActConfig.from_env()
        assert cfg.provider_name == "deepseek"
        assert cfg.api_key == "sk-test"
        assert cfg.base_url == "https://api.deepseek.com"
        assert cfg.model == "deepseek-chat"
        assert cfg.max_turns == 20
