"""Секретарь снят: запись расхода больше не выполняется."""

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.models.agent import AgentInstance
from app.models.user import User
from app.services.agent.agent_tools import execute_agent_tool


@pytest.mark.asyncio
async def test_store_agent_record_refuses_removed_secretary():
    agent_id = uuid4()
    user_id = uuid4()
    agent = AgentInstance(
        id=agent_id,
        user_id=user_id,
        role="dm_assistant",
        status="active",
        config={"template": "secretary"},
        max_chat_id=-75894933081545,
    )
    user = User(id=user_id, max_user_id=12345)
    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    result = await execute_agent_tool(
        MagicMock(),
        MagicMock(),
        user,
        agent,
        "store_agent_record",
        {"table": "records", "data": {"amount": 1000, "category": "Тест"}},
        thread_id=uuid4(),
        allow_test_send=True,
        runtime_chat_id=-75894933081545,
        author="user",
        bot=mock_bot,
    )

    assert result.get("ok") is False
    assert "недоступен" in str(result.get("error") or "")
    mock_bot.send_message.assert_not_awaited()
