"""Tests for chart embedding utilities."""

import json

from codeact.chart import (
    embed_chart,
    extract_png_charts,
    extract_svg_charts,
    strip_charts,
)


class TestEmbedChart:
    def test_embeds_data_url(self):
        url = "data:image/png;base64,abc123"
        marker = embed_chart(url)
        assert marker == "<<CHART:data:image/png;base64,abc123>>"


class TestExtractPngCharts:
    def test_extracts_single_png(self):
        text = "Here is a chart: <<CHART:data:image/png;base64,abc123>> and more text"
        charts = extract_png_charts(text)
        assert charts == ["data:image/png;base64,abc123"]

    def test_extracts_multiple_pngs(self):
        text = (
            "Chart 1: <<CHART:data:image/png;base64,abc>> "
            "Chart 2: <<CHART:data:image/png;base64,def>>"
        )
        charts = extract_png_charts(text)
        assert len(charts) == 2

    def test_no_charts(self):
        assert extract_png_charts("no charts here") == []


class TestExtractSvgCharts:
    def test_extracts_single_svg(self):
        text = 'Result: <<<CHART:{"type":"bar","labels":["A"],"values":[1]}>>>'
        charts = extract_svg_charts(text)
        assert len(charts) == 1
        assert charts[0]["type"] == "bar"

    def test_extracts_multiple_svgs(self):
        text = (
            '<<<CHART:{"type":"pie","labels":["A"],"values":[1]}>>>'
            ' <<<CHART:{"type":"line","labels":["B"],"values":[2]}>>>'
        )
        charts = extract_svg_charts(text)
        assert len(charts) == 2

    def test_ignores_invalid_json(self):
        text = "<<<CHART:{invalid json}>>>"
        assert extract_svg_charts(text) == []

    def test_no_svgs(self):
        assert extract_svg_charts("no charts") == []


class TestStripCharts:
    def test_strips_png_markers(self):
        text = "A <<CHART:data:image/png;base64,abc>> B"
        assert strip_charts(text) == "A  B"

    def test_strips_svg_markers(self):
        text = 'A <<<CHART:{"type":"bar"}>>> B'
        assert strip_charts(text) == "A  B"

    def test_strips_mixed(self):
        text = 'A <<CHART:data:image/png;base64,abc>> B <<<CHART:{"t":"b"}>>> C'
        assert strip_charts(text) == "A  B  C"
