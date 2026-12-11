"""元动作契约：get_supported_actions/get_status/get_version 本地应答，透传动作不入声明。"""

import logging
import types

import pytest

import OneBot12Adapter.Core as core
from OneBot12Adapter.Core import OneBot12Adapter

EXPECTED_ACTIONS = ["get_status", "get_supported_actions", "get_version"]


def make_adapter(monkeypatch):
    adapter = OneBot12Adapter.__new__(OneBot12Adapter)
    adapter.logger = logging.getLogger("ob12-actions-test")
    adapter._platform = "onebot12"
    adapter._running = True
    adapter.connections = {}
    adapter._bot_ids = {"bot": "10001"}
    adapter._api_response_futures = {}
    adapter._accounts_data = {
        "bot": types.SimpleNamespace(mode="client", client_url="ws://stub/ws", client_token="")
    }
    monkeypatch.setattr(
        OneBot12Adapter, "accounts", property(lambda self: self._accounts_data)
    )
    adapter.Api = OneBot12Adapter.Api(adapter)
    return adapter


@pytest.mark.asyncio
async def test_call_api_supported_actions_without_connection(monkeypatch):
    """无连接：call_api 本地应答声明列表。"""
    adapter = make_adapter(monkeypatch)
    resp = await adapter.call_api("get_supported_actions")
    assert resp["status"] == "ok"
    assert resp["retcode"] == 0
    assert resp["data"] == EXPECTED_ACTIONS


@pytest.mark.asyncio
async def test_api_dsl_supported_actions_same_list(monkeypatch):
    adapter = make_adapter(monkeypatch)
    resp = await adapter.Api.get_supported_actions()
    assert resp["status"] == "ok"
    assert resp["data"] == EXPECTED_ACTIONS


@pytest.mark.asyncio
async def test_passthrough_actions_not_declared(monkeypatch):
    """透传标准动作不列入本地声明。"""
    adapter = make_adapter(monkeypatch)
    data = (await adapter.call_api("get_supported_actions"))["data"]
    for action in ("get_self_info", "get_user_info", "send_message", "get_group_list", "upload_file"):
        assert action not in data
    assert data == sorted(set(data))


@pytest.mark.asyncio
async def test_get_version_local(monkeypatch):
    adapter = make_adapter(monkeypatch)
    resp = await adapter.call_api("get_version")
    assert resp["status"] == "ok"
    assert resp["data"]["impl"] == "ErisPulse-OneBot12Adapter"
    assert resp["data"]["version"] == core.__version__
    assert resp["data"]["onebot_version"] == "12"
    assert (await adapter.Api.get_version())["data"] == resp["data"]


@pytest.mark.asyncio
async def test_get_status_offline_and_online(monkeypatch):
    adapter = make_adapter(monkeypatch)
    resp = await adapter.call_api("get_status")
    assert resp["status"] == "ok"
    assert resp["data"]["good"] is False
    assert resp["data"]["bots"] == [
        {"self": {"platform": "onebot12", "user_id": "10001"}, "online": False}
    ]

    adapter.connections["bot"] = types.SimpleNamespace(closed=False)
    resp = await adapter.Api.get_status()
    assert resp["data"]["good"] is True
    assert resp["data"]["bots"][0]["online"] is True


@pytest.mark.asyncio
async def test_get_status_closed_connection_offline(monkeypatch):
    adapter = make_adapter(monkeypatch)
    adapter.connections["bot"] = types.SimpleNamespace(closed=True)
    resp = await adapter.call_api("get_status")
    assert resp["data"]["good"] is False
    assert resp["data"]["bots"][0]["online"] is False