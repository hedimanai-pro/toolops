"""
Name: test_core_features.py

Description: Tests for core SDK features and shortcuts.

Last_updated: 2026-05-16

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from toolops import build_cache_key, cache_manager, readonly, sideeffect, tool
from toolops.cache import FileCache, MemoryCache, SemanticCache
from toolops.resilience import CircuitOpenError


@pytest.mark.asyncio
async def test_stale_if_error_returns_last_good_value():
    """Test stale-if-error serving during upstream failure."""

    cache_manager.register("memory", MemoryCache(), is_default=True)
    calls = 0

    @readonly(cache_backend="memory", cache_ttl=1, stale_ttl=5, stale_if_error=True)
    async def flaky_profile(user_id: str) -> dict[str, int | str]:
        nonlocal calls
        calls += 1
        if calls == 1:
            return {"user_id": user_id, "version": 1}
        raise ValueError("upstream down")

    first = await flaky_profile(user_id="alice")
    await asyncio.sleep(1.1)
    second = await flaky_profile(user_id="alice")

    assert second == first
    assert calls == 2

    entry = await cache_manager.inspect(
        "memory", build_cache_key(flaky_profile.__toolops__, {"user_id": "alice"}, None)
    )
    assert entry is not None
    assert entry["state"] == "stale"


@pytest.mark.asyncio
async def test_fallback_receives_error_and_returns_value():
    """Test fallback handler execution on tool failure."""

    cache_manager.register("memory", MemoryCache(), is_default=True)
    seen_error = None

    async def fallback(item: str, error: Exception) -> dict[str, str]:
        nonlocal seen_error
        seen_error = str(error)
        return {"item": item, "status": "fallback"}

    @readonly(cache_backend="memory", fallback=fallback)
    async def explode(item: str) -> dict[str, str]:
        raise ValueError("boom")

    result = await explode(item="report")

    assert result == {"item": "report", "status": "fallback"}
    assert seen_error is not None
    assert "boom" in seen_error


@pytest.mark.asyncio
async def test_circuit_breaker_short_circuits_after_threshold():
    """Test circuit breaker transition to OPEN after failures."""

    calls = 0

    @sideeffect(
        circuit_breaker=True,
        circuit_failure_threshold=2,
        circuit_recovery_timeout=60,
        fallback=lambda error: f"fallback:{type(error).__name__}",
    )
    async def unstable() -> str:
        nonlocal calls
        calls += 1
        raise RuntimeError("nope")

    first = await unstable()
    second = await unstable()
    third = await unstable()

    assert first == "fallback:RuntimeError"
    assert second == "fallback:RuntimeError"
    assert third == "fallback:CircuitOpenError"
    assert calls == 2


@pytest.mark.asyncio
async def test_invalidate_by_tags_only_evicts_matching_entries():
    """Test selective cache invalidation using tags."""

    cache_manager.register("memory", MemoryCache(), is_default=True)
    calls = 0

    @readonly(
        cache_backend="memory",
        cache_ttl=60,
        cache_tags=lambda kwargs: [f"user:{kwargs['user_id']}", "profile"],
    )
    async def load_profile(user_id: str) -> dict[str, int | str]:
        nonlocal calls
        calls += 1
        return {"user_id": user_id, "call": calls}

    alice_first = await load_profile(user_id="alice")
    bob_first = await load_profile(user_id="bob")
    alice_cached = await load_profile(user_id="alice")

    assert alice_cached == alice_first

    deleted = await cache_manager.invalidate("memory", tags=["user:alice"])
    assert deleted == 1

    alice_after = await load_profile(user_id="alice")
    bob_after = await load_profile(user_id="bob")

    assert alice_after["call"] == 3
    assert bob_after == bob_first


@pytest.mark.asyncio
async def test_coalescing_middleware_integration():
    """Test that coalesce=True correctly merges concurrent decorated calls."""
    cache_manager.register("memory", MemoryCache(), is_default=True)
    calls = 0

    @readonly(cache_backend="memory", cache_ttl=60, coalesce=True)
    async def expensive_op(val: int) -> int:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.1)
        return val * 2

    # Fire 5 concurrent requests for the same value
    results = await asyncio.gather(*[expensive_op(val=10) for _ in range(5)])

    assert all(r == 20 for r in results)
    assert calls == 1


@pytest.mark.asyncio
async def test_f001_ac4_open_circuit_blocks_retries():
    """F-001.AC4: retries never bypass an open circuit."""
    calls = 0

    @tool(
        retry_count=2,
        retry_delay=0.001,
        circuit_breaker=True,
        circuit_failure_threshold=1,
        circuit_recovery_timeout=60,
    )
    async def unstable() -> str:
        nonlocal calls
        calls += 1
        raise RuntimeError("nope")

    with pytest.raises(RuntimeError, match="nope"):
        await unstable()
    assert calls == 3

    for _ in range(2):
        with pytest.raises(CircuitOpenError):
            await unstable()
    assert calls == 3


@pytest.mark.asyncio
async def test_f001_ac5_successful_retry_is_not_a_circuit_failure():
    """F-001.AC5: a call saved by a retry leaves the circuit closed."""
    calls = 0

    @tool(
        retry_count=1,
        retry_delay=0.001,
        circuit_breaker=True,
        circuit_failure_threshold=1,
    )
    async def flaky() -> str:
        nonlocal calls
        calls += 1
        if calls % 2:
            raise RuntimeError("flaky")
        return "ok"

    assert await flaky() == "ok"
    assert await flaky() == "ok"
    assert calls == 4


@pytest.mark.asyncio
async def test_f001_ac15_lossy_result_is_not_persisted(tmp_path, caplog):
    """F-001.AC15: a result JSON would alter is returned but never stored."""
    cache_manager.register("file", FileCache(str(tmp_path)))

    @readonly(cache_backend="file")
    async def matrix() -> dict[int, tuple[int, int]]:
        return {1: (1, 2)}

    with caplog.at_level("WARNING", logger="toolops"):
        assert await matrix() == {1: (1, 2)}
        assert await matrix() == {1: (1, 2)}

    assert "cache_write_error" in caplog.text
    assert not list(tmp_path.iterdir())


@pytest.mark.asyncio
async def test_f001_ac25_stale_value_served_by_open_circuit_stays_stale():
    """F-001.AC25: serving stale data never refreshes its lifetime."""
    cache = MemoryCache()
    cache_manager.register("memory", cache, is_default=True)

    @readonly(
        stale_if_error=True,
        circuit_breaker=True,
        circuit_failure_threshold=1,
        circuit_recovery_timeout=60,
    )
    async def quote() -> str:
        raise RuntimeError("down")

    key = build_cache_key(quote.__toolops__, {}, None)
    await cache.set(key, "old", ttl=-1, stale_ttl=60)

    assert await quote() == "old"
    assert await quote() == "old"

    entry = await cache.inspect(key)
    assert entry is not None
    assert entry["state"] == "stale"


@pytest.mark.asyncio
async def test_f001_ac10_semantic_cache_embeds_the_question():
    """F-001.AC10: the embedder receives the question text, never a hash."""
    seen: list[str] = []

    class Embedder:
        async def embed(self, text: str) -> list[float]:
            seen.append(text)
            return [1.0, 0.0] if "refund" in text.lower() else [0.0, 1.0]

    cache_manager.register("semantic", SemanticCache(Embedder(), threshold=0.9))

    @readonly(cache_backend="semantic")
    async def ask(query: str) -> str:
        return f"answer: {query}"

    assert await ask("Refund policy: how?") == "answer: Refund policy: how?"
    assert await ask("Can I get a refund?") == "answer: Refund policy: how?"
    assert await ask("Capital of France?") == "answer: Capital of France?"
    assert set(seen) == {
        "Refund policy: how?",
        "Can I get a refund?",
        "Capital of France?",
    }


@pytest.mark.asyncio
async def test_f001_ac11_semantic_cache_isolates_tools_and_arguments():
    """F-001.AC11: only the question is fuzzy, everything else must match."""
    embedder = AsyncMock()
    embedder.embed.return_value = [1.0, 0.0]
    cache_manager.register("semantic", SemanticCache(embedder, threshold=0.9))

    @readonly(cache_backend="semantic", sensitive_params=["api_key"])
    async def ask(api_key: str, query: str, lang: str = "en") -> str:
        return f"{api_key}/{query}/{lang}"

    @readonly(cache_backend="semantic")
    async def search(query: str) -> str:
        return f"search/{query}"

    @readonly(cache_backend="semantic")
    async def square(value: int) -> int:
        return value * value

    assert await ask("k1", "hello") == "k1/hello/en"
    assert await ask("k1", "hi") == "k1/hello/en"
    assert await ask("k2", "hi") == "k2/hi/en"
    assert await ask("k1", "hi", lang="fr") == "k1/hi/fr"
    assert await search("hi") == "search/hi"

    @readonly(cache_backend="semantic")
    async def greet(query: str = "hello", lang: str = "en") -> str:
        return f"{query}/{lang}"

    assert await greet() == "hello/en"
    assert await greet(lang="fr") == "hello/fr"

    embedder.embed.reset_mock()
    assert await square(2) == 4
    assert await square(3) == 9
    assert await square(3) == 9
    embedder.embed.assert_not_called()


@pytest.mark.asyncio
async def test_f003_ac9_stale_if_error_works_without_stale_ttl(monkeypatch):
    """F-003.AC9: the last good value is served for a day by default."""
    cache_manager.register("memory", MemoryCache())
    clock = [1_000_000.0]
    monkeypatch.setattr("toolops.cache.base._now", lambda: clock[0])
    monkeypatch.setattr("toolops.cache.memory._now", lambda: clock[0])
    available = True

    @readonly(cache_ttl=60, stale_if_error=True)
    async def price(ticker):
        if not available:
            raise ConnectionError("down")
        return ticker

    assert await price("A") == "A"
    available = False

    clock[0] += 60 + 86_000
    assert await price("A") == "A"

    clock[0] += 1_000
    with pytest.raises(ConnectionError):
        await price("A")
