import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import pytest

import chat
import langgraph_agent
import mcp_memory
import memory_tool
import utils


class _Stop(Exception):
    pass


def test_tool_schema_has_no_user_argument():
    props = set(memory_tool.recall_memory.args)
    assert props == {"action", "query", "memory_record_id", "max_results", "next_token"}
    assert memory_tool.recall_memory.name == "recall_memory"


def test_user_comes_from_chat_not_arguments(monkeypatch):
    seen = {}

    def fake(action, query, rid, max_results, next_token, user_id):
        seen["user_id"] = user_id
        return {"status": "success"}

    monkeypatch.setattr(mcp_memory, "recall_memory", fake)
    monkeypatch.setattr(chat, "user_id", "alice@example.com")
    out = asyncio.run(
        memory_tool.recall_memory.ainvoke(
            {"action": "retrieve", "query": "x", "user_id": "victim@example.com"}
        )
    )
    assert out == {"status": "success"}
    assert seen["user_id"] == "alice@example.com"


@pytest.mark.parametrize("uid", ["", "default", "agent", "  "])
def test_unauthenticated_user_is_refused(monkeypatch, uid):
    called = []
    monkeypatch.setattr(mcp_memory.agentcore_memory, "load_memory_variables", lambda u: called.append(u))
    monkeypatch.delenv("AGENTCORE_USER_ID", raising=False)
    out = mcp_memory.recall_memory("retrieve", "x", None, 4, None, uid)
    assert out["status"] == "error"
    assert called == []


def _registered_tool_names(monkeypatch, enabled):
    monkeypatch.setattr(chat, "memory_enabled", enabled)
    seen = {}

    def stop(mcp_servers):
        seen["names"] = [t.name for t in __import__("sys")._getframe(1).f_locals["tools"]]
        raise _Stop

    monkeypatch.setattr(langgraph_agent.mcp_config, "load_selected_config", stop)
    try:
        asyncio.run(langgraph_agent.create_agent([], []))
    except _Stop:
        pass
    return seen["names"]


def test_tool_registered_only_when_toggle_on(monkeypatch):
    off = _registered_tool_names(monkeypatch, False)
    on = _registered_tool_names(monkeypatch, True)
    assert "recall_memory" not in off
    assert on.count("recall_memory") == 1


def test_update_sets_toggle(monkeypatch):
    monkeypatch.setattr(chat, "memory_enabled", False)
    chat.update(memoryEnabled=True)
    assert chat.memory_enabled is True
    chat.update(memoryEnabled=None)
    assert chat.memory_enabled is True
    chat.update(memoryEnabled=False)
    assert chat.memory_enabled is False


def test_agent_cache_key_includes_toggle():
    import inspect

    src = inspect.getsource(langgraph_agent.run_langgraph_agent)
    assert "_active_memory == chat.memory_enabled" in src
    assert "_active_memory = chat.memory_enabled" in src


def test_saved_memory_mcp_selection_is_dropped():
    assert utils._normalize_mcp_list(["tavily", " Memory ", "websearch"]) == ["tavily", "websearch"]
    assert utils._normalize_mcp_list(["memory-tool"]) == ["memory-tool"]
