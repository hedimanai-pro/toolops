"""
Name: test_decorators.py

Description: Tests for ToolOps decorators and key generation.

Last_updated: 2026-05-16

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

import pytest

from toolops import cache_manager, readonly, sideeffect, stateful, tool
from toolops.cache import MemoryCache


@pytest.mark.asyncio
async def test_tool_decorator_initialization_variants():
    """Test all shortcut decorators and their default configs."""
    cache_manager.register("memory", MemoryCache(), is_default=True)

    @tool(cache_backend="memory")
    async def t1():
        return 1

    @readonly(cache_backend="memory")
    async def t2():
        return 2

    @sideeffect()
    async def t3():
        return 3

    @stateful(cache_backend="memory")
    async def t4():
        return 4

    assert await t1() == 1
    assert await t2() == 2
    assert await t3() == 3
    assert await t4() == 4


@pytest.mark.asyncio
async def test_f001_ac2_sensitive_params_isolate_cache_entries():
    """F-001.AC2: a result is never shared between two credentials."""
    cache_manager.register("memory", MemoryCache(), is_default=True)

    @readonly(cache_backend="memory", sensitive_params=["api_key"])
    async def call_api(api_key: str, query: str):
        if api_key != "secret1":
            raise PermissionError("denied")
        return f"result_{query}"

    assert await call_api(api_key="secret1", query="test") == "result_test"
    assert await call_api(api_key="secret1", query="test") == "result_test"

    with pytest.raises(PermissionError, match="denied"):
        await call_api(api_key="secret2", query="test")

    stats = await cache_manager.stats()
    assert stats["memory"]["hits"] == 1
    assert "secret1" not in "".join(cache_manager.backend("memory")._store)


def test_build_cache_key_logic():
    """Test the low-level cache key construction logic."""
    from toolops.decorators import build_cache_key

    # Standard key
    k1 = build_cache_key("foo", {"a": 1, "b": 2}, None)
    k2 = build_cache_key("foo", {"b": 2, "a": 1}, None)
    assert k1 == k2

    # Selective key
    k3 = build_cache_key("foo", {"a": 1, "b": 2}, ["a"])
    k4 = build_cache_key("foo", {"a": 1, "c": 3}, ["a"])
    assert k3 == k4
    assert k3 != k1


def test_mask_params_logic():
    """Test the sensitive parameter masking for logs."""
    from toolops.decorators import _mask_sensitive_params

    params = {"query": "hello", "api_key": "secret123", "user_password": "p1"}
    masked = _mask_sensitive_params(params)

    assert masked["query"] == "hello"
    assert masked["api_key"] == "***MASKED***"
    assert masked["user_password"] == "***MASKED***"


@pytest.mark.asyncio
async def test_f001_ac1_sensitive_values_are_masked_in_logs(caplog):
    """F-001.AC1: sensitive values never reach the structured logs."""

    @sideeffect(sensitive_params=["session"])
    async def login(session: str, password: str, headers: dict, city: str) -> str:
        return city

    with caplog.at_level("INFO", logger="toolops"):
        await login(
            "SENTINEL_A", "SENTINEL_B", {"Authorization": "SENTINEL_C"}, "Paris"
        )

    assert "SENTINEL" not in caplog.text
    assert "***MASKED***" in caplog.text
    assert "Paris" in caplog.text


@pytest.mark.asyncio
async def test_f001_ac3_same_name_tools_stay_isolated():
    """F-001.AC3: tools sharing a name keep separate caches and breakers."""
    cache_manager.register("memory", MemoryCache(), is_default=True)

    def build(module: str, fail: bool):
        async def search(q: str) -> str:
            if fail:
                raise ValueError("down")
            return module

        search.__module__ = module
        return readonly(circuit_breaker=True, circuit_failure_threshold=1)(search)

    first, second = build("pkg.first", False), build("pkg.second", False)
    broken = build("pkg.broken", True)

    assert await first("x") == "pkg.first"
    with pytest.raises(ValueError, match="down"):
        await broken("x")
    assert await second("x") == "pkg.second"


@pytest.mark.asyncio
async def test_f001_ac17_default_argument_shares_cache_key():
    """F-001.AC17: omitting a default or passing it gives the same key."""
    cache_manager.register("memory", MemoryCache(), is_default=True)
    calls = 0

    @readonly()
    async def fetch(page: int, size: int = 1) -> int:
        nonlocal calls
        calls += 1
        return size

    await fetch(1)
    await fetch(1, 1)
    await fetch(page=1, size=1)
    assert calls == 1

    await fetch(1, 2)
    await fetch(1, True)
    assert calls == 3
