"""
Name: test_observability.py

Description: Tests for metrics and observability providers.

Last_updated: 2026-12-23

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

import json
import re
from importlib.resources import files
from pathlib import Path

import pytest

import toolops
from toolops import cache_manager, prometheus_metrics, readonly, tool
from toolops.cache import MemoryCache
from toolops.cli import build_parser
from toolops.observability import PrometheusMetrics

ROOT = Path(__file__).parent.parent


@pytest.mark.asyncio
async def test_prometheus_metrics_include_cache_and_duration_series():
    """Test that Prometheus metrics are correctly rendered after tool calls."""

    cache_manager.register("memory", MemoryCache(), is_default=True)

    @readonly(cache_backend="memory", cache_ttl=60)
    async def get_weather(city: str) -> dict[str, str]:
        return {"city": city}

    await get_weather(city="Paris")
    await get_weather(city="Paris")

    rendered = prometheus_metrics()

    assert "toolops_tool_calls_total" in rendered
    assert 'tool="get_weather"' in rendered
    assert 'status="success"' in rendered
    assert 'status="cached"' in rendered
    assert "toolops_tool_duration_seconds_bucket" in rendered
    assert "toolops_cache_hits_total" in rendered


def test_f001_ac18_histogram_buckets_and_labels_are_valid():
    """F-001.AC18: buckets are cumulative once and labels are escaped."""
    registry = PrometheusMetrics()
    registry.histogram("h", "Help.", value=0.3, labels={"tool": 'a"b\\c\nd'})
    lines = registry.render().splitlines()

    counts = [int(line.rsplit(" ", 1)[1]) for line in lines if "_bucket" in line]
    assert counts == [0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1]
    assert all('tool="a\\"b\\\\c\\nd"' in line for line in lines[2:])


@pytest.mark.asyncio
async def test_f001_ac19_failures_and_real_retries_are_counted():
    """F-001.AC19: failures are recorded and only actual retries count."""

    @tool(retry_count=1, retry_delay=0.001)
    async def boom() -> None:
        raise ValueError("down")

    @tool()
    async def once() -> None:
        raise ValueError("down")

    for failing in (boom, once):
        with pytest.raises(ValueError, match="down"):
            await failing()

    rendered = prometheus_metrics()
    assert 'status="failed",tool="boom"} 1.0' in rendered
    assert 'toolops_retries_total{tool="boom"} 1.0' in rendered
    assert 'toolops_retries_total{tool="once"}' not in rendered


def test_f001_ac23_package_ships_type_marker():
    """F-001.AC23: the package declares its inline types (PEP 561)."""
    assert (files("toolops") / "py.typed").is_file()


def test_f001_ac24_documentation_matches_the_code():
    """F-001.AC24: documented metrics and versions exist in the code."""
    source = (ROOT / "toolops" / "observability.py").read_text(encoding="utf-8")
    known = set(re.findall(r'"(toolops_[a-z_]+)"', source))
    readmes = [ROOT / "README.md", *(ROOT / "readme").glob("*.md")]
    assert len(readmes) == 10

    for readme in readmes:
        text = readme.read_text(encoding="utf-8")
        cited = set(re.findall(r"`(toolops_[a-z_]+_(?:total|seconds|state))`", text))
        assert cited
        assert cited <= known, readme.name
        assert "coverage-100" not in text, readme.name

    minor = toolops.__version__.rsplit(".", 1)[0]
    assert f"{minor}.x" in (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert f"[{toolops.__version__}]" in (ROOT / "CHANGELOG.md").read_text(
        encoding="utf-8"
    )


def test_f002_ac1_documented_cli_commands_are_valid():
    """F-002.AC1: every documented CLI command is accepted by the parser."""
    documents = [
        ROOT / "README.md",
        ROOT / "docs" / "index.md",
        *(ROOT / "readme").glob("*.md"),
    ]

    for document in documents:
        text = document.read_text(encoding="utf-8")
        commands = re.findall(r"^toolops (--app .+|doctor)$", text, re.MULTILINE)
        assert commands, document.name
        assert not re.search(r"^toolops [a-z].* --app", text, re.MULTILINE)

        for command in commands:
            assert build_parser().parse_args(command.split()).command


def test_f002_ac2_documentation_makes_no_unmeasured_claim():
    """F-002.AC2: no README promises a figure the project does not measure."""
    for readme in [ROOT / "README.md", *(ROOT / "readme").glob("*.md")]:
        assert "90%" not in readme.read_text(encoding="utf-8"), readme.name


@pytest.mark.asyncio
async def test_f003_ac21_cached_calls_are_logged_as_cached(caplog):
    """F-003.AC21: tool_success tells whether the cache served the result."""
    cache_manager.register("memory", MemoryCache())

    @readonly()
    async def lookup(x):
        return x

    with caplog.at_level("INFO", logger="toolops"):
        await lookup(1)
        await lookup(1)

    events = [json.loads(record.message) for record in caplog.records]
    assert [e["cached"] for e in events if e["event"] == "tool_success"] == [
        False,
        True,
    ]


def test_f003_ac25_mysql_authentication_dependency_is_declared():
    """F-003.AC25: MySQL 8 default authentication works after a plain install."""
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    dependencies = project.split("\ndependencies = [")[1].split("\n]")[0]

    assert '"cryptography' in dependencies
