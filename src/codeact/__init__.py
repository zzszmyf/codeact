"""
CodeAct: A Code-as-Action agent framework.

CodeAct replaces fine-grained ReAct tools with a single `exec_python` tool,
allowing LLMs to write and execute Python code to accomplish tasks.
"""

from codeact.agent import CodeActAgent
from codeact.executor import ExecPythonTool, build_sqlite_preamble
from codeact.runner import AgentRunner
from codeact.provider import LLMProvider, LLMService, ProviderConfig
from codeact.chart import extract_svg_charts, strip_charts, embed_chart
from codeact.config import CodeActConfig

__version__ = "0.1.0"

__all__ = [
    "CodeActAgent",
    "ExecPythonTool",
    "build_sqlite_preamble",
    "AgentRunner",
    "LLMProvider",
    "LLMService",
    "ProviderConfig",
    "extract_svg_charts",
    "strip_charts",
    "embed_chart",
    "CodeActConfig",
]
