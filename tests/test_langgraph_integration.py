"""
Name: test_langgraph_integration.py

Description: Tests for LangGraph integration.

Last_updated: 2026-05-16

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

import sys
from types import ModuleType

import pytest

from toolops.integrations.langchain import as_langchain_tool
from toolops.integrations.langgraph import bind_langgraph_node
from toolops.integrations.llamaindex import as_llamaindex_tool


@pytest.mark.asyncio
async def test_bind_langgraph_node_maps_state_and_wraps_output():
    """Test LangGraph node binding with arg mapping and output key."""

    async def get_weather(city: str) -> dict[str, str]:
        return {"city": city, "status": "sunny"}

    node = bind_langgraph_node(
        get_weather,
        arg_map={"city": "target_city"},
        output_key="weather",
    )

    result = await node({"target_city": "Paris"})

    assert result == {"weather": {"city": "Paris", "status": "sunny"}}


@pytest.mark.asyncio
async def test_f003_ac22_async_tools_run_synchronously_in_a_running_loop(monkeypatch):
    """F-003.AC22: LangChain and LlamaIndex can call async tools from a notebook."""

    async def echo(text: str) -> str:
        """Echo."""
        return text

    class StructuredTool:
        @staticmethod
        def from_function(func, **_options):
            return func

    class FunctionTool:
        @staticmethod
        def from_defaults(fn, **_options):
            return fn

    langchain = ModuleType("langchain_core.tools")
    langchain.StructuredTool = StructuredTool
    llamaindex = ModuleType("llama_index.core.tools")
    llamaindex.FunctionTool = FunctionTool
    for name in ("langchain_core", "llama_index", "llama_index.core"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    monkeypatch.setitem(sys.modules, "langchain_core.tools", langchain)
    monkeypatch.setitem(sys.modules, "llama_index.core.tools", llamaindex)

    assert as_langchain_tool(echo)(text="a") == "a"
    assert as_llamaindex_tool(echo)(text="b") == "b"


@pytest.mark.asyncio
async def test_f003_ac23_langgraph_node_accepts_variadic_functions():
    """F-003.AC23: *args and **kwargs are not required state keys."""

    async def step(city: str, *args, **kwargs) -> str:
        return city

    assert await bind_langgraph_node(step)({"city": "Paris"}) == "Paris"
