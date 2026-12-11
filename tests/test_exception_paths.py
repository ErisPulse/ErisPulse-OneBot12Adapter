"""异常路径契约：旧连接关闭失败/超时留痕、坏 JSON 帧不整包打印、disconnect 元事件失败不阻断清理、卡片 alt_message 失败软降级。"""

import asyncio
import json
import logging
import types

import OneBot12Adapter.Core as core
import pytest
from OneBot12Adapter.Core import OneBot12Adapter


def make_adapter(monkeypatch):
    adapter = OneBot12Adapter.__new__(OneBot12Adapter)
    adapter.logger = logging.getLogger("ob12-exc-test")
    adapter._platform = "onebot12"
    adapter._running = True
    adapter.connections = {}
    adapter._pending_connect_meta = set()
    adapter._bot_ids = {}
    adapter._api_response_futures = {}
    adapter._accounts_data = {
        "bot": types.SimpleNamespace(mode="client", client_url="ws://stub/ws", client_token="")
    }
    monkeypatch.setattr(OneBot12Adapter, "accounts", property(lambda self: self._accounts_data))

    async def emit_meta(*args, **kwargs):
        return None

    adapter.emit_meta = emit_meta
    adapter._get_bot_id = lambda name: ""
    adapter._bot_id_display = lambda name: ""
    return adapter


@pytest.mark.asyncio
async def test_close_ws_failure_logged_not_raised(monkeypatch, caplog):
    """断线清理：close 抛错 → debug 留痕（含账户），登记仍被移除，不抛出。"""
    adapter = make_adapter(monkeypatch)

    class BadWS:
        async def close(self):
            raise ConnectionError("stub reset")

    ws = BadWS()
    adapter.connections["bot"] = ws

    with caplog.at_level(logging.DEBUG):
        await adapter._close_ws("bot", ws)

    assert "bot" not in adapter.connections
    assert any(
        r.levelno == logging.DEBUG and "关闭旧 WS 连接失败" in r.message and "bot" in r.message
        for r in caplog.records
    )


@pytest.mark.asyncio
async def test_close_ws_timeout_soft_degrades(monkeypatch, caplog):
    """超时：close 挂起超过 WS_CLOSE_TIMEOUT → debug 留痕，不阻断重连。"""
    adapter = make_adapter(monkeypatch)
    monkeypatch.setattr(adapter, "WS_CLOSE_TIMEOUT", 0.05)

    class HangWS:
        async def close(self):
            await asyncio.Event().wait()

    ws = HangWS()
    adapter.connections["bot"] = ws

    with caplog.at_level(logging.DEBUG):
        await asyncio.wait_for(adapter._close_ws("bot", ws), timeout=5)

    assert "bot" not in adapter.connections
    assert any(
        r.levelno == logging.DEBUG and "关闭旧 WS 连接失败" in r.message for r in caplog.records
    )


@pytest.mark.asyncio
async def test_bad_json_frame_error_without_raw_content(monkeypatch, caplog):
    """坏响应：非法 JSON 帧 → error 留痕含账户与长度，不整包打印原始帧。"""
    adapter = make_adapter(monkeypatch)
    raw = '{"access_token": "stub-secret-token", broken'

    with caplog.at_level(logging.DEBUG):
        await adapter._handle_message(raw, "bot")

    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert any("JSON解析失败" in r.message and "bot" in r.message for r in errors)
    assert all("stub-secret-token" not in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_disconnect_meta_failure_logged_and_cleanup(monkeypatch, caplog):
    """断线：receive 抛错且 disconnect 元事件失败 → debug 留痕，连接登记仍清理。"""
    adapter = make_adapter(monkeypatch)

    async def bad_emit(event, *args, **kwargs):
        if event == "disconnect":
            raise RuntimeError("stub emit fail")

    adapter.emit_meta = bad_emit

    class DropWS:
        async def receive(self):
            raise ConnectionError("stub drop")

    ws = DropWS()
    with caplog.at_level(logging.DEBUG):
        await asyncio.wait_for(adapter._ws_handler(ws, "bot"), timeout=5)

    assert "bot" not in adapter.connections
    assert any(
        r.levelno == logging.DEBUG and "disconnect 元事件失败" in r.message and "bot" in r.message
        for r in caplog.records
    )


@pytest.mark.asyncio
async def test_json_card_alt_message_failure_soft_degrades(monkeypatch, caplog):
    """坏响应：卡片文本提取抛错 → debug 留痕，事件照常发射（无 alt_message）。"""
    adapter = make_adapter(monkeypatch)
    emitted = []

    def boom(data):
        raise ValueError("stub card fail")

    monkeypatch.setattr(core, "_json_card_text", boom)

    import ErisPulse.Core as sdk_core

    async def fake_emit(data):
        emitted.append(data)

    monkeypatch.setattr(sdk_core.adapter, "emit", fake_emit)

    frame = {
        "type": "message",
        "detail_type": "group",
        "message": [{"type": "json", "data": {"x": 1}}],
    }
    with caplog.at_level(logging.DEBUG):
        await adapter._handle_message(json.dumps(frame), "bot")

    assert len(emitted) == 1
    assert "alt_message" not in emitted[0]
    assert any(
        r.levelno == logging.DEBUG and "alt_message 生成失败" in r.message and "bot" in r.message
        for r in caplog.records
    )