"""
Name: test_mcp.py

Description: Tests for Model Context Protocol (MCP) integration.

Last_updated: 2026-12-22

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

from typing import Any

from toolops import readonly, tool
from toolops.integrations.mcp import MCPIntegration


@readonly(cache_backend="memory")
async def sample_tool(city: str, temperature: float, is_raining: bool = False) -> str:
    """
    A sample tool for testing MCP conversion.

    Args:
        city: City name.
        temperature: Current temperature.
        is_raining: Rain status.

    Returns:
        Formatted weather string.
    """

    return f"Weather in {city}: {temperature}C"


def test_mcp_definition_conversion():
    """Test conversion of ToolOps tools to MCP JSON Schema."""

    definition = MCPIntegration.to_mcp_definition(sample_tool)

    assert definition["name"] == "sample_tool"
    assert "sample tool for testing mcp conversion" in definition["description"].lower()

    schema = definition["inputSchema"]
    assert schema["type"] == "object"
    assert "city" in schema["properties"]
    assert "temperature" in schema["properties"]
    assert "is_raining" in schema["properties"]

    assert schema["properties"]["city"]["type"] == "string"
    assert schema["properties"]["temperature"]["type"] == "number"
    assert schema["properties"]["is_raining"]["type"] == "boolean"

    assert "city" in schema["required"]
    assert "temperature" in schema["required"]
    assert "is_raining" not in schema["required"]


def test_mcp_wrap_handler():
    """Test MCP handler wrapping (no-op check)."""

    wrapped = MCPIntegration.wrap_mcp_handler(sample_tool)
    assert wrapped == sample_tool


def test_f001_ac20_mcp_definition_resolves_types_and_custom_name():
    """F-001.AC20: postponed, generic and optional types are resolved."""

    @tool(name="custom_search")
    async def search(
        limit: int, tags: list[str], filters: dict[str, Any], score: float | None
    ) -> str:
        return ""

    definition = MCPIntegration.to_mcp_definition(search)
    types = {
        name: schema["type"]
        for name, schema in definition["inputSchema"]["properties"].items()
    }

    assert definition["name"] == "custom_search"
    assert types == {
        "limit": "integer",
        "tags": "array",
        "filters": "object",
        "score": "number",
    }


def test_f001_ac20_mcp_definition_survives_unresolvable_annotations():
    """F-001.AC20: one unknown annotation does not degrade the others."""

    @tool()
    async def search(limit: int, client: MissingType) -> str:  # noqa: F821
        return ""

    properties = MCPIntegration.to_mcp_definition(search)["inputSchema"]["properties"]

    assert properties["limit"]["type"] == "integer"
    assert properties["client"]["type"] == "string"
