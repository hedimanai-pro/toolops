"""
Name: test_crewai_integration.py

Description: Tests for the CrewAI integration, skipped when crewai is absent.

Last_updated: 2026-12-22

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

import pytest

from toolops import cache_manager, readonly
from toolops.cache import MemoryCache
from toolops.integrations.crewai import as_crewai_tool


@pytest.mark.asyncio
async def test_f001_ac21_crewai_tool_keeps_metadata_and_arguments():
    """F-001.AC21: a ToolOps tool becomes a valid CrewAI tool."""
    pytest.importorskip("crewai")
    cache_manager.register("memory", MemoryCache(), is_default=True)

    @readonly()
    async def research(query: str, limit: int = 5) -> str:
        """Search the archive."""
        return f"{query}:{limit}"

    crew_tool = as_crewai_tool(research, name="archive", description="Find papers.")

    assert crew_tool.name == "archive"
    assert "Find papers." in crew_tool.description
    assert set(crew_tool.args_schema.model_fields) == {"query", "limit"}
    assert await crew_tool.arun(query="ai", limit=2) == "ai:2"


def test_f001_ac21_crewai_tool_runs_synchronously():
    """F-001.AC21: sync and async tools both run through CrewAI's run()."""
    pytest.importorskip("crewai")

    async def double(value: int) -> int:
        """Double a value."""
        return value * 2

    def triple(value: int) -> int:
        """Triple a value."""
        return value * 3

    assert as_crewai_tool(double).run(value=2) == 4
    assert as_crewai_tool(triple).run(value=2) == 6
