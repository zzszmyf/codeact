"""
CodeAct executor — the core `exec_python` tool.

Provides a sandboxed Python code execution environment for agents.
Supports custom preambles, database guards, and configurable timeouts.
"""

import os
import subprocess
import tempfile
import textwrap
import time
from pathlib import Path
from typing import Optional

from agents import function_tool
from agents.tool import ToolOutputText

from codeact.config import CodeActConfig
from codeact.logger import logger


def build_sqlite_preamble(
    db_path: str,
    extra_helpers: Optional[str] = None,
    data_notes: Optional[str] = None,
) -> str:
    """Build a standard SQLite preamble for exec_python tools.

    The preamble injects safe database helpers and guards against
    connecting to unauthorized databases.

    Args:
        db_path: Absolute path to the SQLite database file.
        extra_helpers: Additional Python functions to inject.
        data_notes: Domain-specific notes appended after helpers.

    Returns:
        A Python code string to prepend before agent-generated code.
    """
    preamble = textwrap.dedent(f'''
    import sqlite3
    from pathlib import Path

    DB_PATH = "{db_path}"
    assert Path(DB_PATH).exists(), "Database not found: " + DB_PATH

    # Guard: prevent the agent from connecting to other databases
    _orig_connect = sqlite3.connect

    def _guard_connect(path, *args, **kwargs):
        resolved_target = str(Path(path).resolve())
        resolved_allowed = str(Path(DB_PATH).resolve())
        if resolved_target != resolved_allowed:
            raise RuntimeError(
                "[GUARD] Connection to unauthorized database denied. "
                "Use the pre-injected query() or query_one() helpers. "
                f"Attempted: {{path}} | Allowed: {{DB_PATH}}"
            )
        return _orig_connect(path, *args, **kwargs)

    sqlite3.connect = _guard_connect

    def query(sql, params=None):
        """Execute a SQL query and return rows as a list of dicts."""
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cur = conn.execute(sql, params or [])
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return rows

    def query_one(sql, params=None):
        """Execute a SQL query and return the first row, or None."""
        rows = query(sql, params)
        return rows[0] if rows else None

    def show_table(rows, max_rows=20):
        """Print rows as a markdown table."""
        if not rows:
            print("(no results)")
            return
        cols = list(rows[0].keys())
        print("| " + " | ".join(cols) + " |")
        print("|" + "|".join(["------" for _ in cols]) + "|")
        for r in rows[:max_rows]:
            vals = [str(r.get(c, ""))[:60].replace("\\n", " ") for c in cols]
            print("| " + " | ".join(vals) + " |")
        if len(rows) > max_rows:
            print(f"(showing {{max_rows}}/{{len(rows)}} rows)")
    ''').strip()

    if extra_helpers:
        preamble += "\n\n" + extra_helpers.strip()
    if data_notes:
        preamble += "\n\n# ── Data Notes ──\n" + data_notes.strip()
    preamble += "\n\n# ── User code starts here ──\n"
    return preamble


class ExecPythonTool:
    """Sandboxed Python code execution tool for CodeAct agents.

    This tool writes agent-generated Python code to a temporary file,
    prepends a configurable preamble (e.g., database helpers), executes
    it in a subprocess, and returns stdout/stderr to the agent.
    """

    def __init__(
        self,
        preamble: str = "",
        project_root: Optional[str] = None,
        config: Optional[CodeActConfig] = None,
    ):
        self.preamble = preamble
        self.project_root = Path(project_root) if project_root else Path.cwd()
        self.config = config or CodeActConfig()
        self._log = self.config.log

    def _run_code(self, code: str) -> list:
        """Execute code and return ToolOutputText list."""
        t0 = time.perf_counter()
        full_code = self.preamble + "\n" + code

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, encoding="utf-8"
        ) as f:
            f.write(full_code)
            script_path = f.name

        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PROJECT_ROOT"] = str(self.project_root)

        try:
            proc_result = subprocess.run(
                ["python3", script_path],
                capture_output=True,
                text=True,
                timeout=self.config.exec_timeout,
                env=env,
                cwd=str(self.project_root),
            )
            stdout = proc_result.stdout.strip()
            stderr = proc_result.stderr.strip()
            rc = proc_result.returncode
        except subprocess.TimeoutExpired:
            stdout = ""
            stderr = f"Execution timed out after {self.config.exec_timeout}s"
            rc = -1
        except FileNotFoundError:
            stdout = ""
            stderr = "python3 not found. Ensure Python is installed and available in PATH."
            rc = -1
        finally:
            try:
                os.unlink(script_path)
            except OSError:
                pass

        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        self._log.info(
            "exec_python_done elapsed_ms=%s returncode=%s stdout_len=%s stderr_len=%s",
            elapsed,
            rc,
            len(stdout),
            len(stderr),
        )

        text_parts = []
        if stdout:
            text_parts.append(stdout[: self.config.exec_max_stdout])
        if stderr:
            text_parts.append(
                f"\n[stderr]\n{stderr[: self.config.exec_max_stderr]}"
            )
        if not text_parts:
            text_parts.append("(no output)")

        return [ToolOutputText(text="\n".join(text_parts))]

    def execute(self, code: str) -> list:
        """Execute Python code directly (for testing / programmatic use).

        Returns a list of ToolOutputText objects.
        """
        return self._run_code(code)

    def get_tool(self):
        """Return a function_tool-wrapped exec_python for Agent.tools."""
        _self = self

        @function_tool
        def exec_python(code: str) -> list:
            """Execute Python code in a sandboxed subprocess.

            The code is prepended with a preamble (e.g., DB helpers) before
            execution. Use the pre-injected helpers (query, query_one, etc.)
            instead of importing libraries yourself.

            For charts, do NOT write matplotlib code. Instead, embed chart
            data as `<<<CHART:{"type":"bar","labels":[...],"values":[...]}>>>`
            markers in your final text reply.
            """
            return _self._run_code(code)

        return exec_python
