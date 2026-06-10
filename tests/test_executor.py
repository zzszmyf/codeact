"""Tests for the CodeAct executor."""

import os
import sqlite3
import tempfile

import pytest

from codeact.executor import build_sqlite_preamble, ExecPythonTool
from codeact.config import CodeActConfig


@pytest.fixture
def temp_db():
    """Create a temporary SQLite database for testing."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, age INTEGER)")
    conn.execute("INSERT INTO users (name, age) VALUES ('Alice', 30)")
    conn.execute("INSERT INTO users (name, age) VALUES ('Bob', 25)")
    conn.commit()
    conn.close()
    yield path
    os.unlink(path)


class TestBuildSqlitePreamble:
    def test_includes_db_path(self, temp_db):
        preamble = build_sqlite_preamble(temp_db)
        assert f'DB_PATH = "{temp_db}"' in preamble
        assert "query(" in preamble
        assert "query_one(" in preamble
        assert "show_table(" in preamble

    def test_includes_guard(self, temp_db):
        preamble = build_sqlite_preamble(temp_db)
        assert "_guard_connect" in preamble
        assert "sqlite3.connect = _guard_connect" in preamble

    def test_extra_helpers(self, temp_db):
        preamble = build_sqlite_preamble(temp_db, extra_helpers="def foo(): pass")
        assert "def foo(): pass" in preamble

    def test_data_notes(self, temp_db):
        preamble = build_sqlite_preamble(temp_db, data_notes="Note: be careful")
        assert "Note: be careful" in preamble


class TestExecPythonTool:
    def test_runs_code_successfully(self, temp_db):
        config = CodeActConfig(exec_timeout=5)
        preamble = build_sqlite_preamble(temp_db)
        tool_obj = ExecPythonTool(preamble=preamble, config=config)

        result = tool_obj.execute("rows = query('SELECT * FROM users')\nshow_table(rows)")
        assert len(result) == 1
        text = result[0].text
        assert "Alice" in text
        assert "Bob" in text

    def test_query_one_returns_single_row(self, temp_db):
        config = CodeActConfig(exec_timeout=5)
        preamble = build_sqlite_preamble(temp_db)
        tool_obj = ExecPythonTool(preamble=preamble, config=config)

        result = tool_obj.execute("row = query_one('SELECT * FROM users WHERE name = ?', ['Alice'])\nprint(row)")
        text = result[0].text
        assert "Alice" in text
        assert "30" in text

    def test_guard_blocks_wrong_db(self, temp_db):
        config = CodeActConfig(exec_timeout=5)
        preamble = build_sqlite_preamble(temp_db)
        tool_obj = ExecPythonTool(preamble=preamble, config=config)

        # Try to connect to a different database
        result = tool_obj.execute("import sqlite3\nconn = sqlite3.connect('/tmp/other.db')")
        text = result[0].text
        assert "[GUARD]" in text or "Unauthorized" in text or "denied" in text

    def test_timeout(self, temp_db):
        config = CodeActConfig(exec_timeout=1)
        preamble = build_sqlite_preamble(temp_db)
        tool_obj = ExecPythonTool(preamble=preamble, config=config)

        result = tool_obj.execute("import time\ntime.sleep(10)")
        text = result[0].text
        assert "timed out" in text.lower() or "timeout" in text.lower()

    def test_empty_output(self, temp_db):
        config = CodeActConfig(exec_timeout=5)
        preamble = build_sqlite_preamble(temp_db)
        tool_obj = ExecPythonTool(preamble=preamble, config=config)

        result = tool_obj.execute("pass")
        text = result[0].text
        assert "no output" in text.lower()

    def test_truncation(self, temp_db):
        config = CodeActConfig(exec_timeout=5, exec_max_stdout=10)
        preamble = build_sqlite_preamble(temp_db)
        tool_obj = ExecPythonTool(preamble=preamble, config=config)

        result = tool_obj.execute("print('Hello World')")
        text = result[0].text
        assert len(text) <= 15  # truncated to 10 chars
