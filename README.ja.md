[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-OneBot12Adapter" />

# ErisPulse-OneBot12Adapter

**ErisPulse OneBot 12 アダプター — 基線プロトコル、マルチアカウント & デュアルモード**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

[ErisPulse](https://github.com/ErisPulse/ErisPulse/) フレームワーク用 OneBot V12 基線プロトコルアダプター。マルチアカウントと Server/Client デュアルモード動作に対応。

## インストール

```bash
epsdk install OneBot12Adapter
```

## 設定

`config/config.toml` に追加：

```toml
[OneBotv12_Adapter.accounts.main]
bot_id = "Bot ID"
mode = "server"
server_path = "/onebot12"
server_token = ""
enabled = true

# Client モード例
[OneBotv12_Adapter.accounts.backup]
bot_id = "Another Bot ID"
mode = "client"
client_url = "ws://127.0.0.1:3002"
client_token = ""
enabled = true
```

### 設定フィールド

| フィールド | 型 | 必須 | 説明 |
|-------|------|----------|-------------|
| `bot_id` | string | はい | Bot ID、SDK ルーティングに使用 |
| `mode` | string | いいえ | 動作モード：`server`（受動）または `client`（能動）、デフォルト `server` |
| `server_path` | string | いいえ | Server モード WS パス、デフォルト `/onebot12` |
| `server_token` | string | いいえ | Server モード認証 Token |
| `client_url` | string | いいえ | Client モード WS アドレス、デフォルト `ws://127.0.0.1:3001` |
| `client_token` | string | いいえ | Client モード認証 Token |
| `enabled` | bool | いいえ | 有効にするか（デフォルト true） |
| `platform` | string | いいえ | プラットフォーム識別子、デフォルト `onebot12` |
| `implementation` | string | いいえ | 実装識別子（例 `go-cqhttp`） |

## クイックスタート

```python
from ErisPulse import sdk
from ErisPulse.Core.Event import command, message

@command("hello")
async def hello_handler(event):
    await event.reply("OneBot12 からこんにちは！")

async def main():
    await sdk.run(keep_running=True)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
```

## メッセージ送信

```python
onebot12 = sdk.adapter.get("onebot12")

# テキストメッセージ
await onebot12.Send.To("user", "123456").Text("Hello!")
await onebot12.Send.To("group", "789012").Text("グループメッセージ")

# メディアメッセージ
await onebot12.Send.To("user", "123456").Image("file_id_or_url")
await onebot12.Send.To("user", "123456").Video("file_id_or_url")
await onebot12.Send.To("user", "123456").Audio("file_id_or_url")

# bytes 送信
with open("image.png", "rb") as f:
    await onebot12.Send.To("user", "123456").Image(f.read())

# 位置
await onebot12.Send.To("group", "789012").Location(39.9042, 116.4074, title="北京")
```

### チェーン修飾

```python
# @ユーザー
await onebot12.Send.To("group", "789012").At("123456").Text("Hello!")

# @全員
await onebot12.Send.To("group", "789012").AtAll().Text("公告！")

# メッセージに返信
await onebot12.Send.To("group", "789012").Reply("msg_id").Text("返信内容")

# 組み合わせ使用
await onebot12.Send.To("group", "789012").Reply("msg_id").At("123456").Text("返信と @メンション")
```

### 特定アカウントで送信

```python
# Using でアカウント指定
await onebot12.Send.Using("backup").To("user", "123456").Text("backup アカウントから")
```

### メッセージ操作

```python
# 撤回
await onebot12.Send.To("group", "789012").Recall("message_id")

# 編集
await onebot12.Send.To("group", "789012").Edit("message_id", "新しい内容")

# 生 OB12 メッセージセグメント
await onebot12.Send.To("group", "789012").Raw_ob12([
    {"type": "text", "data": {"text": "Hello"}},
    {"type": "image", "data": {"file_id": "xxx"}}
])
```

## 動作モード

### Server モード（デフォルト）

WS サーバーを起動し OneBot12 実装クライアントの接続を待ちます。複数クライアントが同一サーバーに接続するシナリオに適します。

### Client モード

OneBot12 実装へ能動的に接続します。自動再接続に対応（30 秒間隔）。

## イベント処理

OneBot12 アダプターは標準形式イベントをそのまま透過し、変換不要です。ErisPulse 標準イベントハンドラーを使用：

```python
from ErisPulse.Core.Event import message, notice, request, meta

@message.on_message()
async def handle_message(event):
    text = event.get_text()
    user_id = event.get_user_id()
    group_id = event.get_group_id()
    await event.reply(f"受信: {text}")

@notice.on_group_increase()
async def handle_member_increase(event):
    group_id = event.get_group_id()
    user_id = event.get_user_id()
    await event.reply(f"ようこそ {user_id} さん、グループへ！")

@request.on_friend_request()
async def handle_friend_request(event):
    user_id = event.get_user_id()
    comment = event.get_comment()
```

### イベント拡張フィールド

すべてのイベントに元のイベントタイプを保持する `onebot12_raw_type` フィールドが自動付与されます。

## API 呼び出し

```python
# 直接 API 呼び出し
resp = await onebot12.call_api(
    "get_user_info",
    _account_id="main",
    user_id="123456"
)

# 自身情報取得
info = await onebot12.call_api("get_self_info", _account_id="main")
```

### レスポンス形式

```python
# 成功
{"status": "ok", "retcode": 0, "data": {...}, "message_id": "xxx", "message": ""}

# 失敗
{"status": "failed", "retcode": 10003, "data": None, "message_id": "", "message": "エラー説明"}
```

## 参考リンク

- [ErisPulse メインリポジトリ](https://github.com/ErisPulse/ErisPulse/)
- [OneBot V12 プロトコルドキュメント](https://12.onebot.dev/)
