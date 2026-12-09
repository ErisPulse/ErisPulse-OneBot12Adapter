"""OneBot12 发送动作的参数、目标和账户契约。"""

import asyncio
import logging

import pytest

from ErisPulse.runtime.context import current_event_account
from OneBot12Adapter.Core import OneBot12Adapter


@pytest.fixture
def captured_adapter():
    adapter = OneBot12Adapter.__new__(OneBot12Adapter)
    adapter._platform = "onebot12"
    adapter.logger = logging.getLogger("ob12-send-test")
    calls = []

    async def call_api(endpoint, _account_id=None, **params):
        calls.append({"action": endpoint, "account_id": _account_id, "params": params})
        return {"status": "ok", "retcode": 0, "data": {"message_id": "m1"}, "message": ""}

    adapter.call_api = call_api
    return adapter, calls


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target_type, expected_type, target_key",
    [("user", "private", "user_id"), ("private", "private", "user_id"), ("group", "group", "group_id")],
)
async def test_raw_message_uses_protocol_fields(captured_adapter, target_type, expected_type, target_key):
    adapter, calls = captured_adapter
    send = OneBot12Adapter.Send(adapter).To(target_type, "target1").Using("bot1")
    segment = {"type": "text", "data": {"text": "hello"}}

    response = await send.Raw_ob12(segment)

    assert response["status"] == "ok"
    assert calls == [{
        "action": "send_message",
        "account_id": "bot1",
        "params": {"detail_type": expected_type, target_key: "target1", "message": [segment]},
    }]


@pytest.mark.asyncio
async def test_channel_preserves_guild_and_extension_params(captured_adapter):
    adapter, calls = captured_adapter
    send = OneBot12Adapter.Send(adapter).To("channel", "channel1")
    message = [{"type": "text", "data": {"text": "hello"}}]

    await send.Raw_ob12(message, guild_id="guild1", **{"custom.silent": True})

    assert calls[0]["params"] == {
        "detail_type": "channel",
        "guild_id": "guild1",
        "channel_id": "channel1",
        "message": message,
        "custom.silent": True,
    }


@pytest.mark.asyncio
async def test_modifiers_do_not_change_input_or_repeat(captured_adapter):
    adapter, calls = captured_adapter
    send = OneBot12Adapter.Send(adapter).To("group", "g1").At("u1")
    message = [{"type": "text", "data": {"text": "hello"}}]

    await send.Raw_ob12(message)
    await send.Raw_ob12(message)

    assert calls[0]["params"]["message"] == [{"type": "mention", "data": {"user_id": "u1"}}, *message]
    assert calls[1]["params"]["message"] == message
    assert message == [{"type": "text", "data": {"text": "hello"}}]


@pytest.mark.asyncio
@pytest.mark.parametrize("explicit_account", [None, "explicit"])
async def test_send_binds_event_account(captured_adapter, explicit_account):
    adapter, calls = captured_adapter
    send = OneBot12Adapter.Send(adapter).To("user", "u1")
    if explicit_account is not None:
        send = send.Using(explicit_account)
    token = current_event_account.set("event-account")
    try:
        await send.Text("hello")
    finally:
        current_event_account.reset(token)
    assert calls[0]["account_id"] == (explicit_account or "event-account")


@pytest.mark.asyncio
@pytest.mark.parametrize("target_type, expected_type, target_key", [
    ("user", "private", "user_id"), ("private", "private", "user_id"), ("group", "group", "group_id"),
])
@pytest.mark.parametrize("message", ["hello", [{"type": "text", "data": {"text": "hello"}}]])
async def test_batch_uses_same_target_mapping(captured_adapter, target_type, expected_type, target_key, message):
    adapter, calls = captured_adapter
    send = OneBot12Adapter.Send(adapter).Using("bot1")

    results = await asyncio.gather(*send.Batch(["first", "second"], message, target_type))

    assert all(result["status"] == "ok" for result in results)
    expected_message = [{"type": "text", "data": {"text": "hello"}}]
    assert calls == [
        {"action": "send_message", "account_id": "bot1", "params": {
            "detail_type": expected_type, target_key: target, "message": expected_message,
        }}
        for target in ("first", "second")
    ]


@pytest.mark.asyncio
async def test_batch_captures_account_before_await(captured_adapter):
    adapter, calls = captured_adapter
    send = OneBot12Adapter.Send(adapter)
    token = current_event_account.set("event-account")
    try:
        pending = send.Batch(["u1"], "hello")
    finally:
        current_event_account.reset(token)
    await asyncio.gather(*pending)
    assert calls[0]["account_id"] == "event-account"


@pytest.mark.asyncio
async def test_batch_channel_preserves_guild_and_extensions(captured_adapter):
    adapter, calls = captured_adapter
    send = OneBot12Adapter.Send(adapter).Using("bot1")

    await asyncio.gather(*send.Batch(
        ["channel1", "channel2"], "hello", "channel", guild_id="guild1", **{"custom.silent": True}
    ))

    for target, call in zip(("channel1", "channel2"), calls):
        assert call["params"] == {
            "detail_type": "channel", "channel_id": target, "guild_id": "guild1",
            "message": [{"type": "text", "data": {"text": "hello"}}], "custom.silent": True,
        }
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_empty_batch_makes_no_calls(captured_adapter):
    adapter, calls = captured_adapter
    assert OneBot12Adapter.Send(adapter).Batch([], "hello") == []
    assert calls == []
