"""Chart embedding utilities for CodeAct agents.

Two marker formats are supported:
  <<CHART:data:image/...;base64,...>>  — legacy PNG base64 (from matplotlib)
  <<<CHART:{"type":"bar","labels":[...],"values":[...],"title":"..."}>>>  — SVG data
"""

import json
import re

# Legacy: base64 PNG markers from matplotlib/exec_python
_PNG_MARKER_RE = re.compile(r"<<CHART:(data:image/\w+;base64,[^>]+)>>")

# New: SVG data markers — agent embeds chart JSON in reply
_SVG_MARKER_RE = re.compile(r"<<<CHART:(\{[^>]+\})>>>")


def embed_chart(data_url: str) -> str:
    """Embed a chart data URL as a legacy PNG marker in tool output text."""
    return f"<<CHART:{data_url}>>"


def extract_png_charts(text: str) -> list[str]:
    """Extract all legacy PNG chart data URLs from text."""
    return [m.group(1) for m in _PNG_MARKER_RE.finditer(text)]


def extract_svg_charts(text: str) -> list[dict]:
    """Extract SVG chart data from <<<CHART:{...}>>> markers.

    Returns a list of dicts like:
        {"type": "bar", "labels": [...], "values": [...], "title": "..."}
    """
    charts = []
    for m in _SVG_MARKER_RE.finditer(text):
        try:
            charts.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            pass
    return charts


def strip_charts(text: str) -> str:
    """Remove all chart markers from text and return clean text."""
    text = _PNG_MARKER_RE.sub("", text)
    text = _SVG_MARKER_RE.sub("", text)
    return text.strip()
