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


def test_save_to_memory_is_noop_when_toggle_off(monkeypatch):
    called = []
    monkeypatch.setattr(chat, "memory_enabled", False)
    monkeypatch.setattr(
        chat, "initiate_memory", lambda: called.append("init"), raising=True
    )
    monkeypatch.setattr(
        mcp_memory.agentcore_memory,
        "save_conversation_to_memory",
        lambda *a, **k: called.append("save"),
    )
    chat.save_to_memory("q", "a")
    assert called == []


def test_save_to_memory_saves_for_current_user(monkeypatch):
    saved = []
    monkeypatch.setattr(chat, "memory_enabled", True)
    monkeypatch.setattr(chat, "user_id", "alice@example.com")
    monkeypatch.setattr(chat, "memory_id", None)
    monkeypatch.setattr(chat, "actor_id", None)
    monkeypatch.setattr(chat, "session_id", None)
    monkeypatch.setattr(
        mcp_memory.agentcore_memory,
        "load_memory_variables",
        lambda u: ("mem-1", mcp_memory.agentcore_memory.resolve_memory_actor_id(u), "s-1", "/users/x"),
    )
    monkeypatch.setattr(
        mcp_memory.agentcore_memory,
        "save_conversation_to_memory",
        lambda mid, aid, sid, q, r: saved.append((mid, aid, sid, q, r)),
    )
    chat.save_to_memory("질문", "답변")
    assert len(saved) == 1
    mid, aid, sid, q, r = saved[0]
    assert (mid, sid, q, r) == ("mem-1", "s-1", "질문", "답변")
    assert aid == mcp_memory.agentcore_memory.resolve_memory_actor_id("alice@example.com")


def test_save_to_memory_never_raises(monkeypatch):
    monkeypatch.setattr(chat, "memory_enabled", True)
    monkeypatch.setattr(chat, "memory_id", None)

    def boom(u):
        raise RuntimeError("aws down")

    monkeypatch.setattr(mcp_memory.agentcore_memory, "load_memory_variables", boom)
    chat.save_to_memory("q", "a")  # must not propagate


def test_run_saves_only_final_answer_without_refs():
    import inspect

    src = inspect.getsource(langgraph_agent.run_langgraph_agent)
    save_at = src.index("chat.save_to_memory(query, result)")
    refs_at = src.index("chat._format_references_markdown(references)")
    assert save_at < refs_at
    assert "if chat.memory_enabled and not skip_memory" in src


def test_cancelled_run_is_not_saved_to_memory():
    import inspect

    src = inspect.getsource(langgraph_agent.run_langgraph_agent)
    assert "run_cancel.is_cancelled(session_id)" in src
    cancel_at = src.index("run_cancel.is_cancelled(session_id)")
    save_at = src.index("chat.save_to_memory(query, result)")
    assert cancel_at < save_at
    # a later branch must not reset the skip flag
    assert "skip_memory = False" in src and src.count("skip_memory = False") == 1


def test_run_cancel_flag_behaviour():
    import run_cancel

    run_cancel.request_cancel("sess-x")
    assert run_cancel.is_cancelled("sess-x")
    run_cancel.clear("sess-x")
    assert not run_cancel.is_cancelled("sess-x")
