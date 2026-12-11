"""OneBot12 多账户连接、事件接收与动作协议适配。"""

import asyncio
import base64 as _base64
import json
import os
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Dict, List, Optional, Union

from ErisPulse.Core import client, router
from ErisPulse.Core.Bases import BaseConfig, BotAccountConfig
from ErisPulse.Core.Bases.adapter import BaseAdapter, RequestDSL
from ErisPulse.Core.Bases.websocket import WSMessage

from .i18n import OneBot12I18n

try:
    from ErisPulse.runtime.tasks import spawn_background
except ImportError:  # pragma: no cover
    spawn_background = None

__version__ = "4.6.8"

# 软依赖的框架最低版本（运行时检测，仅提示不强制）
MIN_FRAMEWORK_VERSION = (2, 7, 1)

# get_supported_actions 返回的动作名：本地应答的元动作。
# 其余标准动作名原样透传 OB12 服务端，实际支持范围取决于服务端实现，不列入。
SUPPORTED_ACTIONS = (
    "get_status",
    "get_supported_actions",
    "get_version",
)

# OneBot12 标准消息段类型与常见扩展段类型（仅用于未知段告警，透传不受限）
_OB12_SEGMENT_TYPES = {
    "text",
    "mention",
    "mention_all",
    "reply",
    "image",
    "voice",
    "audio",
    "video",
    "file",
    "location",
    "sticker",
    "embed",
    "markdown",
    "forward",
}


def _forward_node_text(node: Dict) -> str:
    """提取合并转发节点 content 中全部 text 段文本（段间直接连接）"""
    data = node.get("data") or {}
    return "".join(
        str(seg.get("data", {}).get("text") or "")
        for seg in (data.get("content") or [])
        if isinstance(seg, dict) and seg.get("type") == "text"
    )


def _json_card_text(data: Dict) -> str:
    """从 json 消息段的 data 字段提取可读文本。

    OneBot12 的 json 卡片没有统一 schema：常见来源（QQ 小程序/分享卡、
    音乐/视频分享、链接卡片）把标题放在 title/prompt/preview/desc/text/
    content 等字段。按优先级取首个非空值拼成一行摘要；解析不出时保留
    长度线索（如 [json 卡片 · 386 字符]），绝不抛异常——卡片段解析失败
    不能拖垮整条消息。
    """
    if not isinstance(data, dict):
        return ""
    payload = data.get("data")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            payload = {"text": payload}
    if not isinstance(payload, dict):
        return ""
    # 部分实现把真实内容再包一层 meta/data
    for wrapper_key in ("meta", "data"):
        inner = payload.get(wrapper_key)
        if isinstance(inner, dict) and not any(
            payload.get(k) for k in ("title", "prompt", "desc", "preview", "text")
        ):
            payload = {**inner, **payload}
    parts = []
    for key in ("title", "prompt", "desc", "description", "preview", "text", "content", "shareOrigin", "appName"):
        value = payload.get(key)
        if isinstance(value, dict):
            value = value.get("title") or value.get("text")
        if isinstance(value, str) and value.strip():
            text = " ".join(str(value).split())
            if text and text not in parts:
                parts.append(text)
        if len(parts) >= 3:
            break
    if parts:
        return "｜".join(parts)
    raw = json.dumps(payload, ensure_ascii=False)
    return f"[json 卡片 · {len(raw)} 字符]"


def _ensure_request_id(data: Dict) -> None:
    """保障 request 事件顶层 request_id：优先原生字段，OB11 风格实现用 flag；皆无则不合成"""
    request_id = data.get("request_id") or data.get("flag")
    if request_id:
        data["request_id"] = str(request_id)


def _forward_nodes_plain(nodes, separator: str = "\n") -> str:
    """合并转发节点降级纯文本：每条「昵称: 正文」（OB12 标准无 node 段与转发 API）"""
    lines = []
    for node in nodes if isinstance(nodes, list) else [nodes]:
        if not isinstance(node, dict):
            continue
        data = node.get("data") or {}
        nickname = str(data.get("nickname") or "").strip()
        text = _forward_node_text(node).strip()
        if nickname and text:
            lines.append(f"{nickname}: {text}")
        elif text:
            lines.append(text)
    return separator.join(lines)


@dataclass
class OneBot12GlobalConfig(BaseConfig):
    """OneBot12 适配器全局配置"""

    pass


@dataclass
class OneBot12AccountConfig(BotAccountConfig):
    """OneBot12 账户配置"""

    mode: str = field(
        default="server",
        metadata={
            "description": {"i18n": "OneBotv12_Adapter.mode", "default": "连接模式: server(被动) 或 client(主动)"},
            "required": False,
            "ui": {
                "widget": "select",
                "group": "connection",
                "order": 2,
                "options": [
                    {"label": {"i18n": "OneBotv12_Adapter.mode_server", "default": "Server"}, "value": "server"},
                    {"label": {"i18n": "OneBotv12_Adapter.mode_client", "default": "Client"}, "value": "client"},
                ],
            },
        },
    )
    server_path: Optional[str] = field(
        default="/onebot12",
        metadata={
            "description": {"i18n": "OneBotv12_Adapter.server_path", "default": "Server模式 WebSocket 路径"},
            "required": False,
            "ui": {
                "widget": "text",
                "group": "server",
                "order": 3,
                "show_if": {"field": "mode", "op": "eq", "value": "server"},
            },
        },
    )
    server_token: Optional[str] = field(
        default="",
        metadata={
            "description": {"i18n": "OneBotv12_Adapter.server_token", "default": "Server模式认证Token"},
            "required": False,
            "secret": True,
            "ui": {
                "widget": "password",
                "group": "server",
                "order": 4,
                "show_if": {"field": "mode", "op": "eq", "value": "server"},
            },
        },
    )
    client_url: Optional[str] = field(
        default="ws://127.0.0.1:3001",
        metadata={
            "description": {"i18n": "OneBotv12_Adapter.client_url", "default": "Client模式 WebSocket 地址"},
            "required": False,
            "ui": {
                "widget": "text",
                "group": "client",
                "order": 5,
                "show_if": {"field": "mode", "op": "eq", "value": "client"},
            },
        },
    )
    client_token: Optional[str] = field(
        default="",
        metadata={
            "description": {"i18n": "OneBotv12_Adapter.client_token", "default": "Client模式认证Token"},
            "required": False,
            "secret": True,
            "ui": {
                "widget": "password",
                "group": "client",
                "order": 6,
                "show_if": {"field": "mode", "op": "eq", "value": "client"},
            },
        },
    )
    implementation: Optional[str] = field(
        default="",
        metadata={
            "description": {"i18n": "OneBotv12_Adapter.implementation", "default": "实现标识（如 Lagrange, Napcat）"},
            "required": False,
            "ui": {"widget": "text", "group": "advanced", "order": 7},
        },
    )


# 分组显示名（WebUI 用）
OneBot12GlobalConfig._schema_meta = {
    "group_labels": {
        "connection": {"i18n": "OneBotv12_Adapter.group_connection", "default": "连接设置"},
        "server": {"i18n": "OneBotv12_Adapter.group_server", "default": "服务端模式"},
        "client": {"i18n": "OneBotv12_Adapter.group_client", "default": "客户端模式"},
        "advanced": {"i18n": "OneBotv12_Adapter.group_advanced", "default": "高级设置"},
    }
}


class OneBot12Adapter(BaseAdapter):
    """
    OneBot12 协议适配器

    作为 ErisPulse 框架的基线协议适配器，完全遵循 OneBot v12 标准。

    {!--< tips >!--}
    1. 支持 WebSocket Server/Client 混合运行模式
    2. 支持多账户并行运行，每个账户独立管理连接和状态
    3. 自动识别 bot_id，event.reply() 无需手动指定账户
    4. 提供完整的 ApiDSL 标准动作接口
    {!--< /tips >!--}
    """

    min_sdk_version = "2.12.3"

    ConfigClass = OneBot12GlobalConfig
    AccountConfigClass = OneBot12AccountConfig
    I18nClass = OneBot12I18n

    # ---- 客户端 WS 重连行为参数（connect / _listen / _close_ws 使用）----
    # 退避序列 base*2^(n-1)（含 ±JITTER 比例抖动），封顶 MAX_DELAY；
    # 连续失败达 MAX_FAILURES 后每次等待 COOLDOWN 秒再试探，成功后不永久停止
    WS_RECONNECT_BASE_DELAY = 1.0
    WS_RECONNECT_MAX_DELAY = 60.0
    WS_RECONNECT_JITTER = 0.2
    WS_RECONNECT_MAX_FAILURES = 8
    WS_RECONNECT_COOLDOWN = 300.0
    # 连接存活 ≥ WS_STABLE_SECS 秒视为稳定，断开后退避计数清零
    WS_STABLE_SECS = 60.0
    # WS 心跳 ping 间隔；接收空闲超过 WS_RECEIVE_TIMEOUT 秒判定半开并触发重连
    WS_HEARTBEAT_SECS = 30.0
    WS_RECEIVE_TIMEOUT = 90.0
    # 重连前关闭旧连接的等待上限
    WS_CLOSE_TIMEOUT = 5.0

    class EventMixin:
        """
        OneBot12 平台事件扩展方法

        注册到事件包装类后，可在事件处理器中直接调用。
        """

        def get_raw_event(self) -> dict:
            """获取 OneBot12 原始事件数据（onebot12_raw）"""
            return self.get("onebot12_raw", {}) or {}

        def get_raw_type(self) -> str:
            """获取原始事件类型（onebot12_raw_type）"""
            return self.get("onebot12_raw_type", "") or ""

        def get_implementation(self) -> str:
            """获取 OneBot12 实现标识"""
            raw = self.get_raw_event()
            return raw.get("implementation", "") or ""

    class Api(BaseAdapter.Api):
        """
        OneBot12 标准 API 动作实现（ApiDSL）

        标准动作名直接委托给 call_api，实际支持范围由后端决定。

        {!--< tips >!--}
        1. 所有标准动作（get_self_info/get_user_info/get_group_info 等）由后端原生支持
        2. 平台扩展动作通过 call("action_name", ...) 直接调用
        3. 不支持的动作由后端返回错误，透传即可
        4. 元动作 get_status/get_version/get_supported_actions 本地应答
        {!--< /tips >!--}
        """

        async def get_status(self) -> dict:
            """获取适配器运行状态（本地账户连接状态）

            :return: 标准响应，data 含 good（任一账户在线）与 bots
                （每项 self{platform, user_id} 与 online）
            """
            ad = self._adapter
            bots = []
            for name in ad.accounts:
                ws = ad.connections.get(name)
                online = ad._running and ws is not None and not getattr(ws, "closed", False)
                bots.append({
                    "self": {"platform": ad.platform, "user_id": ad._bot_ids.get(name, "")},
                    "online": online,
                })
            return ad.make_response(data={"good": any(b["online"] for b in bots), "bots": bots})

        async def get_version(self) -> dict:
            """获取适配器版本信息（本地应答）

            :return: 标准响应，data 含 impl / version / onebot_version
            """
            return self._adapter.make_response(
                data={
                    "impl": "ErisPulse-OneBot12Adapter",
                    "version": __version__,
                    "onebot_version": "12",
                }
            )

        async def get_supported_actions(self) -> dict:
            """获取支持的动作列表（本地可保证集合）

            仅列本地应答的元动作；其余 OneBot12 标准动作名原样透传服务端，
            协议期望服务端支持，实际覆盖取决于所连接服务端实现，不列入。

            :return: 标准响应，data 为排序的动作名字符串数组
            """
            return self._adapter.make_response(data=list(SUPPORTED_ACTIONS))

    class Send(BaseAdapter.Send):
        """
        OneBot12 消息发送 DSL

        {!--< tips >!--}
        1. 支持文本、图片、音频、视频、文件等多种消息类型
        2. 支持消息撤回和编辑
        3. 支持批量发送
        4. 支持位置和贴纸消息
        {!--< /tips >!--}
        """

        def Text(self, text: str):
            return self.Raw_ob12([{"type": "text", "data": {"text": text}}])

        @staticmethod
        def _is_base64_blob(text: str) -> bool:
            """判断裸字符串是否为 base64 数据（长度 ≥ 100、4 字符对齐、仅 base64 字符集）"""
            if len(text) < 100 or len(text) % 4 != 0:
                return False
            return re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", text) is not None

        async def _build_media_data(self, file) -> Optional[Dict]:
            """将 file 归一为 OB12 文件段 data（file_base64 或 file_id）；下载或读取失败返回 None"""
            if isinstance(file, bytes):
                return {"file_base64": _base64.b64encode(file).decode("ascii")}
            if not isinstance(file, str) or not file:
                return None
            if file.startswith(("http://", "https://")):
                try:
                    resp = await client.get(file, timeout=300)
                    content = await resp.read()
                except Exception:
                    return None
                return {"file_base64": _base64.b64encode(content).decode("ascii")}
            if file.startswith("data:"):
                payload = file.split(",", 1)[1] if "," in file else ""
                return {"file_base64": payload}
            if file.startswith("base64://"):
                return {"file_base64": file[len("base64://"):]}
            is_path = False
            if file.startswith("file://"):
                file = file[len("file://"):]
                is_path = True
            elif self._is_base64_blob(file):
                return {"file_base64": file}
            else:
                is_path = "/" in file or "\\" in file or (len(file) > 2 and file[1] == ":")
            if is_path:
                try:
                    with open(os.path.abspath(file), "rb") as f:
                        content = f.read()
                except Exception:
                    return None
                return {"file_base64": _base64.b64encode(content).decode("ascii")}
            return {"file_id": file}

        def _media_error(self, file) -> dict:
            """返回媒体文件下载/读取失败的标准失败响应"""
            name = file if isinstance(file, str) else f"<{type(file).__name__}>"
            return self._adapter.make_error(
                retcode=10003, message=f"文件下载或读取失败: {name}"
            )

        def Image(self, file: Union[str, bytes], filename: str = "image.png"):
            async def _do_send():
                data = await self._build_media_data(file)
                if data is None:
                    return self._media_error(file)
                if "file_base64" in data:
                    data["file_name"] = filename
                return await self.Raw_ob12([{"type": "image", "data": data}])

            return asyncio.create_task(_do_send())

        def Audio(self, file: Union[str, bytes], filename: str = "audio.ogg"):
            async def _do_send():
                data = await self._build_media_data(file)
                if data is None:
                    return self._media_error(file)
                if "file_base64" in data:
                    data["file_name"] = filename
                return await self.Raw_ob12([{"type": "audio", "data": data}])

            return asyncio.create_task(_do_send())

        def Voice(self, file: Union[str, bytes], filename: str = "voice.ogg"):
            return self.Audio(file, filename)

        def Video(self, file: Union[str, bytes], filename: str = "video.mp4"):
            async def _do_send():
                data = await self._build_media_data(file)
                if data is None:
                    return self._media_error(file)
                if "file_base64" in data:
                    data["file_name"] = filename
                return await self.Raw_ob12([{"type": "video", "data": data}])

            return asyncio.create_task(_do_send())

        def File(self, file: Union[str, bytes], filename: Optional[str] = None):
            async def _do_send():
                data = await self._build_media_data(file)
                if data is None:
                    return self._media_error(file)
                if filename:
                    data["filename"] = filename
                return await self.Raw_ob12([{"type": "file", "data": data}])

            return asyncio.create_task(_do_send())

        def Location(
            self, latitude: float, longitude: float, title: str = "", content: str = ""
        ):
            data = {"latitude": latitude, "longitude": longitude}
            if title:
                data["title"] = title
            if content:
                data["content"] = content
            return self.Raw_ob12([{"type": "location", "data": data}])

        def Sticker(self, file_id: str):
            return self.Raw_ob12([{"type": "onebot12_sticker", "data": {"file_id": file_id}}])

        @staticmethod
        def _message_params(
            target_type: Optional[str],
            target_id: Optional[str],
            message: List[Dict],
            /,
            **params: Any,
        ) -> Dict[str, Any]:
            """{!--< internal-use >!--} 将 SDK 发送目标映射为 OB12 动作参数。"""
            detail_type = "private" if target_type in ("user", "private") else target_type
            params["detail_type"] = detail_type
            params["message"] = message
            target_key = {"private": "user_id", "group": "group_id", "channel": "channel_id"}.get(detail_type or "")
            if target_key is not None:
                params[target_key] = str(target_id) if target_id is not None else None
            return params

        def Raw_ob12(self, message: Union[Dict, List[Dict]], **kwargs: Any) -> asyncio.Task[Dict[str, Any]]:
            """发送 OneBot12 消息段，频道发送须在 kwargs 中提供 guild_id。
            :param message: [dict | list[dict]] 单个消息段或消息段列表。
            :param kwargs: [Any] guild_id 与后端支持的扩展参数。
            :return: [asyncio.Task] 等待后得到标准动作响应。
            """
            if isinstance(message, dict):
                message = [message]

            # node 段降级为「昵称: 正文」纯文本（OB12 标准无 node 段）
            message = [
                {"type": "text", "data": {"text": _forward_nodes_plain(seg)}}
                if isinstance(seg, dict) and seg.get("type") == "node"
                else seg
                for seg in message
            ]

            # onebot12_ 前缀段剥前缀透传
            message = [
                {**seg, "type": str(seg.get("type"))[len("onebot12_"):]}
                if isinstance(seg, dict) and str(seg.get("type")).startswith("onebot12_")
                else seg
                for seg in message
            ]

            for seg in message:
                if isinstance(seg, dict) and str(seg.get("type")) not in _OB12_SEGMENT_TYPES:
                    self._adapter.logger.warning(
                        f"未知的消息段类型 {seg.get('type')!r}，原样透传给 OneBot 实现"
                    )

            segments = self._apply_modifiers(message)
            self._reset_modifiers()
            params = self._message_params(self._target_type, self._target_id, segments, **kwargs)
            account_id = self.send_context.get("account_id")

            async def _do_send():
                return await self._adapter.call_api(
                    endpoint="send_message",
                    _account_id=account_id,
                    **params,
                )

            return asyncio.create_task(_do_send())

        def _reset_modifiers(self):
            """重置 At/AtAll/Reply 修饰器状态"""
            self._at_user_ids.clear()
            self._reply_message_id = None
            self._at_all = False

        def Recall(self, message_id: Union[str, int]):
            return asyncio.create_task(
                self._adapter.call_api(
                    endpoint="delete_message",
                    _account_id=self.send_context.get("account_id"),
                    message_id=str(message_id),
                )
            )

        def Edit(self, message_id: Union[str, int], content: Union[str, List[Dict]]):
            if isinstance(content, str):
                content = [{"type": "text", "data": {"text": content}}]
            return asyncio.create_task(
                self._adapter.call_api(
                    endpoint="edit_message",
                    _account_id=self.send_context.get("account_id"),
                    message_id=str(message_id),
                    content=content,
                )
            )

        def Batch(
            self,
            target_ids: List[str],
            message: Union[str, List[Dict]],
            target_type: str = "user",
            **kwargs: Any,
        ) -> List[Awaitable[Dict[str, Any]]]:
            """构造批量发送协程，私聊目标 user/private 均使用 OB12 private。
            :param target_ids: [list[str]] 目标 ID 列表。
            :param message: [str | list[dict]] 文本或消息段列表。
            :param target_type: [str] 目标类型，默认 user。
            :param kwargs: [Any] 频道发送所需的 guild_id 与后端扩展参数。
            :return: [list[Awaitable]] 调用方等待的发送协程列表。
            """
            segments = [{"type": "text", "data": {"text": message}}] if isinstance(message, str) else message
            account_id = self.send_context.get("account_id")
            return [
                self._adapter.call_api(
                    endpoint="send_message",
                    _account_id=account_id,
                    **self._message_params(target_type, target_id, segments, **kwargs),
                )
                for target_id in target_ids
            ]

    class Request(RequestDSL):
        """
        OneBot12 请求操作 DSL

        用于处理好友请求和群请求（加群/邀请），提供接受和拒绝操作。
        委托后端扩展动作 handle_quick_request，该动作不属于 OneBot12 基线。
        """

        async def _do_accept(self, **kwargs) -> dict[str, Any]:
            return await self._do_action(approve=True, **kwargs)

        async def _do_reject(self, **kwargs) -> dict[str, Any]:
            return await self._do_action(approve=False, **kwargs)

        async def _do_action(self, approve: bool, **kwargs) -> dict[str, Any]:
            try:
                result = await self._adapter.call_api(
                    endpoint="handle_quick_request",
                    _account_id=self._account_id or self.request_context.get("account_id"),
                    request_flag=self._request_id,
                    approve=approve,
                    **{k: v for k, v in kwargs.items() if not k.startswith("_")},
                )
                return result
            except Exception as e:
                return self._adapter.make_error(message=str(e))

    def __init__(self, sdk_ref=None):
        super().__init__(sdk_ref)
        self.connections: Dict[str, Any] = {}
        self._api_response_futures: Dict[str, Dict[str, asyncio.Future]] = {}
        self.reconnect_tasks: Dict[str, asyncio.Task] = {}
        self._bot_ids: Dict[str, str] = {}
        self._pending_connect_meta: set = set()
        self._running = False
        self.default_timeout = 30
        self.default_retry_interval = 30

        self._check_framework_version()
        self._get_logger().info(f"OneBot12Adapter v{__version__} 已加载")

    @staticmethod
    def _parse_version(version_str: str) -> tuple:
        """解析版本号为可比较的三元组（忽略 dev/预发布后缀，如 2.8.0-dev.3 → (2, 8, 0)）"""
        parts = []
        for piece in str(version_str).split("."):
            digits = "".join(ch for ch in piece if ch.isdigit())
            parts.append(int(digits) if digits else 0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts[:3])

    def _check_framework_version(self):
        """软依赖检测：框架版本过低时打警告（不阻断加载）"""
        try:
            from importlib.metadata import version as _pkg_version

            raw = _pkg_version("ErisPulse")
        except Exception as e:
            # 框架未以分发包安装时取不到版本，跳过版本提示
            self._get_logger().debug(f"读取框架版本失败，跳过版本提示: {e}")
            return
        try:
            if self._parse_version(raw) < MIN_FRAMEWORK_VERSION:
                self._get_logger().warning(
                    f"当前 ErisPulse 版本 {raw} 过低：OneBot12Adapter v{__version__} 需要 >= "
                    f"{'.'.join(map(str, MIN_FRAMEWORK_VERSION))}"
                    "（Api DSL / spawn_background 等特性），"
                    "部分功能可能不可用，建议升级框架"
                )
        except Exception as e:
            # 版本比较失败不阻断加载，仅放弃过低版本提示
            self._get_logger().debug(f"框架版本比较失败，跳过版本提示: {e}")

    def _get_config_key(self) -> str:
        return "OneBotv12_Adapter"

    def _get_bot_id(self, account_name: str) -> str:
        return self._bot_ids.get(account_name, "")

    def _bot_id_display(self, account_name: str) -> str:
        return self._bot_ids.get(account_name, "待确认")

    def _update_bot_id(self, account_name: str, self_id: str):
        old = self._bot_ids.get(account_name)
        if not old:
            self.logger.info(f"账户 {account_name} 自动识别 bot_id: {self_id}")
        elif old != self_id:
            self.logger.warning(f"账户 {account_name} bot_id 变更: {old} → {self_id}")
        self._bot_ids[account_name] = self_id
        account = (self._accounts_data or {}).get(account_name)
        if account is not None:
            setattr(account, "bot_id", self_id)

    async def call_api(self, endpoint: str, _account_id: str = None, **params):
        """调用 OneBot12 服务端 API（元动作本地应答 + 动作名透传）

        :param endpoint: 动作名（标准动作或后端扩展动作）
        :param _account_id: 账户标识（旧参数名，与 params 内 account_id 双兼容）
        :param params: 动作参数
        :return: 标准响应结果
        """
        # 元动作本地应答（不依赖账户连接）；其余动作名原样透传服务端
        if endpoint == "get_supported_actions":
            return self.make_response(data=list(SUPPORTED_ACTIONS))
        if endpoint == "get_status":
            return await self.Api.get_status()
        if endpoint == "get_version":
            return await self.Api.get_version()
                # 标准字段 account_id 与旧名 _account_id 双兼容（ApiDSL.Using 传标准名）
        account_id = params.pop("account_id", None) or _account_id
        account_name, account = self._resolve_account(account_id)

        connection = self.connections.get(account_name)
        if not connection:
            return self.make_error(retcode=33001, message=f"账户 {account_name} 尚未连接")

        if hasattr(connection, "closed") and connection.closed:
            return self.make_error(retcode=33001, message=f"账户 {account_name} 的连接已关闭")

        if account_name not in self._api_response_futures:
            self._api_response_futures[account_name] = {}

        echo = str(hash((str(params), account_name, endpoint)))
        future = asyncio.get_event_loop().create_future()
        self._api_response_futures[account_name][echo] = future

        payload = {"action": endpoint, "params": params, "echo": echo}

        try:
            await connection.send_text(json.dumps(payload))
        except Exception as e:
            self.logger.error(
                f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 发送请求失败: {str(e)}"
            )
            if echo in self._api_response_futures[account_name]:
                del self._api_response_futures[account_name][echo]
            raise

        try:
            self.logger.debug(
                f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 请求: {payload}"
            )

            raw_response = await asyncio.wait_for(future, timeout=self.default_timeout)

            self.logger.debug(
                f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 响应: {raw_response}"
            )

            message_id = ""
            if isinstance(raw_response.get("data"), dict):
                message_id = str(raw_response["data"].get("message_id", ""))

            retcode = raw_response.get("retcode", 0)
            status = "ok" if retcode == 0 else "failed"

            resp = self.make_response(
                status=status,
                retcode=retcode,
                data=raw_response.get("data"),
                message_id=message_id,
                message=raw_response.get("message", ""),
                raw=raw_response,
            )
            resp["onebot12_raw"] = raw_response

            return resp

        except asyncio.TimeoutError:
            self.logger.error(
                f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) API调用超时: {endpoint}"
            )
            if not future.done():
                future.cancel()

            return self.make_error(
                retcode=33001,
                message=f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) API调用超时: {endpoint}",
                raw=None,
            )

        finally:

            async def cleanup():
                await asyncio.sleep(0.1)
                if (
                    account_name in self._api_response_futures
                    and echo in self._api_response_futures[account_name]
                ):
                    del self._api_response_futures[account_name][echo]

            asyncio.create_task(cleanup())

    def _ws_reconnect_delay(self, failures: int) -> float:
        """
        计算第 failures 次连续失败后的重连等待秒数

        退避序列为 WS_RECONNECT_BASE_DELAY * 2^(failures-1)，封顶
        WS_RECONNECT_MAX_DELAY，叠加 ±WS_RECONNECT_JITTER 比例抖动；
        failures >= WS_RECONNECT_MAX_FAILURES 时固定返回
        WS_RECONNECT_COOLDOWN（冷却后继续试探，不永久停止）。

        :param failures: int 连续失败次数（>= 1）
        :return: float 等待秒数
        """
        if failures >= self.WS_RECONNECT_MAX_FAILURES:
            return self.WS_RECONNECT_COOLDOWN
        base = min(
            self.WS_RECONNECT_BASE_DELAY * (2 ** (failures - 1)),
            self.WS_RECONNECT_MAX_DELAY,
        )
        return base * (1.0 + random.uniform(-self.WS_RECONNECT_JITTER, self.WS_RECONNECT_JITTER))

    async def _close_ws(self, account_name: str, ws: Any) -> None:
        """
        显式关闭旧 WS 连接并清理登记（幂等，关闭异常不影响重连）

        :param account_name: str 账户名
        :param ws: Any 待关闭的连接对象（可为 None）
        :return: [None] 无返回值
        """
        if ws is not None and self.connections.get(account_name) is ws:
            self.connections.pop(account_name, None)
        if ws is None:
            return
        try:
            await asyncio.wait_for(ws.close(), timeout=self.WS_CLOSE_TIMEOUT)
        except Exception as e:
            # best-effort：连接可能已被对端断开，close 失败/超时不阻断重连
            self.logger.debug(f"账户 {account_name} 关闭旧 WS 连接失败: {e}")

    async def connect(self, account_name: str):
        """
        以 Client 模式连接 OneBot12 服务（断线自动重连）

        重连等待为指数退避+抖动+上限，连续失败达上限后进入冷却再试探；
        每轮重连前显式关闭旧连接；连接存活超过 WS_STABLE_SECS 视为稳定，
        断开后退避计数清零。_running 为 False 时退出循环。

        :param account_name: str 账户名
        :return: [None] 无返回值
        :raises ValueError: 账户不存在
        """
        if account_name not in self.accounts:
            raise ValueError(f"账户 {account_name} 不存在")

        account = self.accounts[account_name]
        if account.mode != "client":
            return

        headers = {}
        if account.client_token:
            headers["Authorization"] = f"Bearer {account.client_token}"

        url = account.client_url

        failures = 0
        while self._running:
            ws = None
            connected_at = None
            try:
                self.logger.info(
                    f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 正在连接: {url}"
                )
                ws = await client.ws_connect(url, headers=headers, heartbeat=self.WS_HEARTBEAT_SECS)
                connected_at = time.monotonic()
                self.connections[account_name] = ws
                self.logger.info(
                    f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 连接成功"
                )
                await self.emit_meta("connect", self._get_bot_id(account_name))
                if not self._get_bot_id(account_name):
                    self._pending_connect_meta.add(account_name)
                await self._listen(account_name)
            except Exception as e:
                if not self._running:
                    return
                self.logger.error(
                    f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 连接失败: {str(e)}"
                )
            finally:
                await self._close_ws(account_name, ws)
            if not self._running:
                return
            if connected_at is not None and time.monotonic() - connected_at >= self.WS_STABLE_SECS:
                failures = 0
            failures += 1
            delay = self._ws_reconnect_delay(failures)
            self.logger.info(
                f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) "
                f"{delay:.1f}秒后重连（连续失败 {failures} 次）..."
            )
            await asyncio.sleep(delay)

    async def _listen(self, account_name: str):
        """
        监听 WebSocket 连接的消息流

        接收空闲超过 WS_RECEIVE_TIMEOUT 秒判定半开连接并退出（由 connect 重连）；
        CLOSE/ERROR 帧或异常同样退出，退出时发出 disconnect 元事件。

        :param account_name: str 账户名
        :return: [None] 无返回值
        """
        connection = self.connections.get(account_name)
        if not connection:
            return

        account = self.accounts.get(account_name)

        try:
            while True:
                try:
                    msg = await asyncio.wait_for(connection.receive(), timeout=self.WS_RECEIVE_TIMEOUT)
                except asyncio.TimeoutError:
                    self.logger.warning(
                        f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) "
                        f"接收空闲超过 {self.WS_RECEIVE_TIMEOUT:.0f} 秒，判定半开连接，触发重连"
                    )
                    break
                if msg.type == WSMessage.TEXT:
                    # 文本帧可能含 token/敏感内容，只留长度不打印内容
                    self.logger.debug(
                        f"账户 {account_name} 收到WS文本 (len={len(str(msg.data))})"
                    )
                    asyncio.create_task(self._handle_message(msg.data, account_name))
                elif msg.type == WSMessage.BINARY:
                    self.logger.debug(f"账户 {account_name} 收到WS二进制数据")
                elif msg.type == WSMessage.CLOSE:
                    self.logger.info(
                        f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 收到CLOSE帧"
                    )
                    break
                elif msg.type == WSMessage.ERROR:
                    self.logger.error(
                        f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 收到ERROR帧"
                    )
                    break
                else:
                    self.logger.warning(
                        f"账户 {account_name} 收到未知消息类型: {msg.type}"
                    )
        except Exception as e:
            self.logger.error(
                f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 监听异常: {str(e)}",
                exc_info=True,
            )
        finally:
            try:
                await self.emit_meta(
                    "disconnect", self._get_bot_id(account_name) if account else ""
                )
            except Exception as e:
                # best-effort：disconnect 元事件发射失败不阻断连接清理
                self.logger.debug(f"账户 {account_name} 断开时发射 disconnect 元事件失败: {e}")
            self.connections.pop(account_name, None)

    async def _handle_message(self, raw_msg: str, account_name: str):
        try:
            data = json.loads(raw_msg)
            account = self.accounts.get(account_name)
            if not account:
                return

            if "echo" in data:
                future = self._api_response_futures.get(account_name, {}).get(
                    data["echo"]
                )
                if future and not future.done():
                    future.set_result(data)
                return

            from ErisPulse.Core import adapter as adapter_mgr

            if data:
                raw_type = data.get("type", "")

                data["onebot12_raw"] = dict(data)
                data["onebot12_raw_type"] = raw_type or ""

                data["platform"] = self._platform

                if raw_type == "request":
                    _ensure_request_id(data)

                # json 卡片段无 text 段：生成可读 alt_message 供框架 extract_text
                # 与上层触发判定/上下文/文本匹配使用；已有 alt_message 时不覆盖
                try:
                    _msg_segments = data.get("message")
                    if isinstance(_msg_segments, list):
                        _card_texts = [
                            _json_card_text(seg.get("data"))
                            for seg in _msg_segments
                            if isinstance(seg, dict) and seg.get("type") == "json"
                        ]
                        _readable = " ".join(t for t in _card_texts if t)
                        if _readable and not str(data.get("alt_message") or "").strip():
                            data["alt_message"] = _readable
                except Exception as e:
                    # 卡片结构异常软降级：跳过 alt_message 生成，事件照常发射；原始帧可能含敏感内容，不写入日志
                    self.logger.debug(f"账户 {account_name} json 卡片 alt_message 生成失败（跳过）: {e}")

                if "self" not in data:
                    data["self"] = {}
                if not data.get("self", {}).get("user_id"):
                    data["self"]["user_id"] = self._get_bot_id(account_name)
                data["self"]["platform"] = self._platform
                data["self"]["account_id"] = account_name

                event_self_id = data.get("self", {}).get("user_id", "")
                if event_self_id:
                    self._update_bot_id(account_name, str(event_self_id))
                    if account_name in self._pending_connect_meta:
                        self._pending_connect_meta.discard(account_name)
                        await self.emit_meta("connect", str(event_self_id))

                await adapter_mgr.emit(data)

        except json.JSONDecodeError as e:
            # 原始帧可能含 token/敏感内容，只留长度与解析错误位置
            self.logger.error(f"账户 {account_name} JSON解析失败 (len={len(raw_msg)}): {e}")
        except Exception as e:
            self.logger.error(f"账户 {account_name} 消息处理异常: {str(e)}")

    async def _ws_handler(self, websocket, account_name: str = "default"):
        account = self.accounts.get(account_name)
        if account:
            self.logger.info(
                f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 客户端已连接"
            )

        self.connections[account_name] = websocket

        await self.emit_meta(
            "connect", self._get_bot_id(account_name) if account else ""
        )
        if account and not self._get_bot_id(account_name):
            self._pending_connect_meta.add(account_name)

        try:
            while True:
                msg = await websocket.receive()
                if msg.type == WSMessage.TEXT:
                    asyncio.create_task(self._handle_message(msg.data, account_name))
                elif msg.type in (WSMessage.CLOSE, WSMessage.ERROR):
                    break
        except Exception:
            self.logger.info(
                f"账户 {account_name} (bot_id: {self._bot_id_display(account_name) if account else ''}) 客户端断开连接"
            )
        finally:
            try:
                await self.emit_meta(
                    "disconnect", self._get_bot_id(account_name) if account else ""
                )
            except Exception as e:
                # best-effort：disconnect 元事件发射失败不阻断连接清理
                self.logger.debug(f"账户 {account_name} 断开时发射 disconnect 元事件失败: {e}")
            if account_name in self.connections:
                del self.connections[account_name]

    async def _auth_handler(self, websocket, account_name: str = "default"):
        if account_name not in self.accounts:
            await websocket.close(code=1008)
            return False

        account = self.accounts[account_name]
        if account.server_token:
            client_token = websocket.headers.get("Authorization", "").replace(
                "Bearer ", ""
            )
            if not client_token:
                query = dict(websocket.query_params)
                client_token = query.get("token", "")

            if client_token != account.server_token:
                self.logger.warning(
                    f"账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) Token无效"
                )
                await websocket.close(code=1008)
                return False
        return True

    async def register_websocket(self):
        for account_name, account in self.enabled_accounts.items():
            if account.mode == "server":
                path = account.server_path

                def make_ws_handler(name):
                    async def handler(ws):
                        await self._ws_handler(ws, name)

                    return handler

                def make_auth_handler(name):
                    async def handler(ws):
                        return await self._auth_handler(ws, name)

                    return handler

                router.register_websocket(
                    f"{self._platform}_{account_name}",
                    path,
                    make_ws_handler(account_name),
                    auth_handler=make_auth_handler(account_name),
                )
                self.logger.info(
                    f"已注册账户 {account_name} (bot_id: {self._bot_id_display(account_name)}) 的Server路由: {path}"
                )

    async def start(self):
        self._running = True

        server_accounts = [
            name for name, acc in self.enabled_accounts.items() if acc.mode == "server"
        ]
        client_accounts = [
            name for name, acc in self.enabled_accounts.items() if acc.mode == "client"
        ]

        if server_accounts:
            await self.register_websocket()

        for account_name in client_accounts:
            self.logger.info(
                f"启动Client模式账户: {account_name} (bot_id: {self._bot_id_display(account_name)})"
            )
            coro = self.connect(account_name)
            # 生命周期任务使用 spawn_background（owner 归属，shutdown 自动回收）
            self.reconnect_tasks[account_name] = (
                spawn_background(coro) if spawn_background is not None else asyncio.create_task(coro)
            )

        enabled_count = len(server_accounts) + len(client_accounts)
        self.logger.info(f"OneBot12适配器启动完成，共 {enabled_count} 个账户")

    async def shutdown(self):
        self._running = False

        for task in self.reconnect_tasks.values():
            if not task.done():
                task.cancel()
        self.reconnect_tasks.clear()

        for account_name, connection in list(self.connections.items()):
            account = self.accounts.get(account_name)
            try:
                if hasattr(connection, "closed") and not connection.closed:
                    await connection.close()
            except Exception as e:
                self.logger.error(
                    f"关闭账户 {account_name} (bot_id: {self._bot_id_display(account_name) if account else ''}) 连接失败: {str(e)}"
                )
        self.connections.clear()

        self.logger.info("OneBot12适配器已关闭")
