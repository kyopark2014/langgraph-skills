"""In-process ``recall_memory`` tool (no stdio MCP server).

Registered only when the Settings Memory toggle is on. The user is never a tool
argument: it is read from ``chat.user_id``, which the authenticated request sets, and
``mcp_memory`` fails closed when there is no authenticated user.
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

from langchain_core.tools import tool

try:
    from application import chat
except ImportError:  # pragma: no cover
    import chat
import mcp_memory

_DESCRIPTION = """Look up the user's long-term memories and profile BEFORE answering personal questions.

Call this tool whenever the answer depends on stored personal context, for example:
home/office address, commute, preferred transport, schedule, diet, brands,
or anything the user previously shared (Korean: 집, 회사, 통근, 선호, 주소, 프로필).

Do NOT guess personal facts. Prefer retrieve first; use list if retrieve is empty.

Actions:
- retrieve: Semantic search (recommended default).
    Example: action="retrieve", query="집 주소 회사 위치 통근 교통"
- list: Browse stored memory / profile records in the user namespace.
- get: Fetch one record by memory_record_id.

Args:
    action: One of "retrieve", "list", "get"
    query: Search text for retrieve (required for retrieve)
    memory_record_id: Required for get
    max_results: Result cap (default: 4)
    next_token: Optional pagination token

Returns:
    Dict with matching memory content or operation status
"""


@tool("recall_memory", description=_DESCRIPTION)
async def recall_memory(
    action: str,
    query: Optional[str] = None,
    memory_record_id: Optional[str] = None,
    max_results: Optional[int] = 4,
    next_token: Optional[str] = None,
) -> Dict[str, Any]:
    user_id = chat.user_id
    return await asyncio.to_thread(
        mcp_memory.recall_memory,
        action, query, memory_record_id, max_results, next_token, user_id,
    )
