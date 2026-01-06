[English](README.md) | [簡體中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-OneBot12Adapter" />

# ErisPulse-OneBot12Adapter

**ErisPulse OneBot 12 適配器 — 基線協議，多帳戶 / Server·Client 雙模式**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---


基於 [ErisPulse](https://github.com/ErisPulse/ErisPulse/) 框架的 OneBot V12 基線協議適配器，支持多帳號、Server/Client 雙模式運行。

## 安裝

```bash
epsdk install OneBot12Adapter
```

## 配置

在 `config/config.toml` 中添加：

```toml
[OneBotv12_Adapter.accounts.main]
bot_id = "機器人ID"
mode = "server"
server_path = "/onebot12"
server_token = ""
enabled = true

# Client 模式示例
[OneBotv12_Adapter.accounts.backup]
bot_id = "另一個機器人ID"
mode = "client"
client_url = "ws://127.0.0.1:3002"
client_token = ""
enabled = true
```

### 配置欄位

| 欄位 | 類型 | 必填 | 說明 |
|------|------|------|------|
| `bot_id` | string | 是 | 機器人ID，用於SDK路由 |
| `mode` | string | 否 | 運行模式：`server`（被動）或 `client`（主動），預設 `server` |
| `server_path` | string | 否 | Server 模式 WS 路徑，預設 `/onebot12` |
| `server_token` | string | 否 | Server 模式認證 Token |
| `client_url` | string | 否 | Client 模式 WS 地址，預設 `ws://127.0.0.1:3001` |
| `client_token` | string | 否 | Client 模式認證 Token |
| `enabled` | bool | 否 | 是否啟用（預設 true） |
| `platform` | string | 否 | 平台標識，預設 `onebot12` |
| `implementation` | string | 否 | 實現標識（如 `go-cqhttp`） |

## 快速開始

```python
from ErisPulse import sdk
from ErisPulse.Core.Event import command, message

@command("hello")
async def hello_handler(event):
    await event.reply("Hello from OneBot12!")

async def main():
    await sdk.run(keep_running=True)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
```

## 訊息發送

```python
onebot12 = sdk.adapter.get("onebot12")

# 文字訊息
await onebot12.Send.To("user", "123456").Text("Hello!")
await onebot12.Send.To("group", "789012").Text("群訊息")

# 媒體訊息
await onebot12.Send.To("user", "123456").Image("file_id_or_url")
await onebot12.Send.To("user", "123456").Video("file_id_or_url")
await onebot12.Send.To("user", "123456").Audio("file_id_or_url")

# 發送 bytes
with open("image.png", "rb") as f:
    await onebot12.Send.To("user", "123456").Image(f.read())

# 位置
await onebot12.Send.To("group", "789012").Location(39.9042, 116.4074, title="北京")
```

### 鏈式修飾

```python
# @用戶
await onebot12.Send.To("group", "789012").At("123456").Text("你好！")

# @全體
await onebot12.Send.To("group", "789012").AtAll().Text("通知！")

# 回覆訊息
await onebot12.Send.To("group", "789012").Reply("msg_id").Text("回覆內容")

# 組合使用
await onebot12.Send.To("group", "789012").Reply("msg_id").At("123456").Text("回覆並@")
```

### 指定帳戶發送

```python
# 使用 Using 指定帳戶
await onebot12.Send.Using("backup").To("user", "123456").Text("來自備用帳戶")
```

### 訊息操作

```python
# 撤回
await onebot12.Send.To("group", "789012").Recall("message_id")

# 編輯
await onebot12.Send.To("group", "789012").Edit("message_id", "新內容")

# 原始 OB12 訊息段
await onebot12.Send.To("group", "789012").Raw_ob12([
    {"type": "text", "data": {"text": "你好"}},
    {"type": "image", "data": {"file_id": "xxx"}}
])
```

## 運行模式

### Server 模式（預設）

啟動 WS 伺服器等待 OneBot12 實現端連線。適用於多客戶端連線同一服務端的場景。

### Client 模式

主動連線 OneBot12 實現端。支持自動重連（間隔 30 秒）。

## 事件處理

OneBot12 適配器直接 pass-through 標準格式事件，無需轉換。使用 ErisPulse 標準事件處理器：

```python
from ErisPulse.Core.Event import message, notice, request, meta

@message.on_message()
async def handle_message(event):
    text = event.get_text()
    user_id = event.get_user_id()
    group_id = event.get_group_id()
    await event.reply(f"收到: {text}")

@notice.on_group_increase()
async def handle_member_increase(event):
    group_id = event.get_group_id()
    user_id = event.get_user_id()
    await event.reply(f"歡迎 {user_id} 加入群!")

@request.on_friend_request()
async def handle_friend_request(event):
    user_id = event.get_user_id()
    comment = event.get_comment()
```

### 事件擴展欄位

所有事件自動添加 `onebot12_raw_type` 欄位保留原始事件類型。

## API 調用

```python
# 直接 API 調用
resp = await onebot12.call_api(
    "get_user_info",
    _account_id="main",
    user_id="123456"
)

# 獲取自身訊息
info = await onebot12.call_api("get_self_info", _account_id="main")
```

### 響應格式

```python
# 成功
{"status": "ok", "retcode": 0, "data": {...}, "message_id": "xxx", "message": ""}

# 失敗
{"status": "failed", "retcode": 10003, "data": None, "message_id": "", "message": "錯誤描述"}
```

## 參考連結

- [ErisPulse 主庫](https://github.com/ErisPulse/ErisPulse/)
- [OneBot V12 協議文件](https://12.onebot.dev/)
