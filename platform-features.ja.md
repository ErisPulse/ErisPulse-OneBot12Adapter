[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# OneBot12 プラットフォーム特性ドキュメント

OneBot12Adapter は OneBot V12 プロトコル上に構築され、ErisPulse フレームワークの基線プロトコルアダプターとして機能します。

---

## ドキュメント情報

- 対応モジュールバージョン: 4.6.6
- メンテナー: ErisPulse
- プロトコルバージョン: OneBot V12
- 最終更新: 2026-12-11

## 基本情報

- プラットフォーム概要：OneBot V12 は汎用チャットボットアプリケーションインターフェース標準であり、ErisPulse フレームワークの基線プロトコル
- アダプター名：OneBot12Adapter
- 対応プロトコル/API バージョン：OneBot V12
- マルチアカウント対応：完全なマルチアカウントアーキテクチャ；複数の OneBot12 アカウントを同時設定・実行可能

## v5 パラダイム更新（4.3.0）

本アダプターは v5 パラダイムアラインメントを完了（段階的アップグレード、API 互換）：

- **イベント透過**：バックエンドの OneBot12 イベントにアダプターが送信元アカウントと生データフィールドを補完；OB11 フィールドマッピングは行わない
- **spawn_background タスク帰属**：Client モード接続タスクは Runtime.spawn_background を使用（owner 帰属、shutdown 時自動回収）
- **フレームワーク軟依存**：アダプターのインストールは ErisPulse ハード依存を宣言せず、pip 解決時のフレームワークバージョン調整を回避；実行時に ErisPulse>=2.7.1 を検出し、低すぎる場合はログで通知
- **起動バージョンログ**：初期化時に OneBot12Adapter vX.Y.Z ロード済みと出力

既存能力：マルチアカウント、Api DSL 標準アクション名透過（例 get_self_info）、バックエンド拡張依存の Request DSL（event.approve() / event.reject()）、EventMixin、i18n。

## 標準化アラインメント

本節はアダプターが ErisPulse 標準化規範に整合する動作を説明します。規範詳細は SDK ドキュメント《リクエスト操作規範》（`docs/zh-CN/standards/request-action-spec.md`）と《API レスポンス規範》（`docs/zh-CN/standards/api-response.md`）を参照。

### リクエストイベントと Request DSL

- **request_id 保障**：リクエストイベント透過時にトップレベル `request_id` フィールドを保障（ネイティブ `request_id` 優先；OB11 スタイル実装は `flag` フィールドのマッピングにフォールバック；両方ない場合は合成しない）、Request DSL が使用
- **デフォルトアカウントフォールバック**：`Request` DSL（`handle_quick_request` アクションベース）で `Using()` 明示指定がない場合、リクエストイベントの送信元アカウント（`request_context`）にフォールバックし、イベントチェーン内の `event.approve()`/`event.reject()` の正しいルーティングを保証

### 送信アクションパラメータ

- 通常送信と `Batch` はどちらも OB12 の `message` パラメータを使用し、`content` は使わない。
- SDK の `user` / `private` ターゲットは `detail_type="private"` と `user_id` にマッピング；グループチャットは `group` と `group_id` を使用；適用されない空ターゲットフィールドは付加しない。
- チャンネルは `detail_type="channel"` と `channel_id` を保持；呼び出し側は `Raw_ob12(..., guild_id="g1")` または `Batch(..., target_type="channel", guild_id="g1")` で所属 guild を指定；バックエンド拡張パラメータは透過維持。
- バッチ送信は待機すべきコルーチンリストを返し、アカウントはバッチ作成時に紐付け；呼び出し側は `asyncio.gather(*pending)` で結果を待機可能。

### call_api エラー処理

- アカウント未接続または接続切断時、`call_api` は `ConnectionError` を送出せず標準失敗レスポンス（`status="failed"`、`retcode=33001`）を返す
- API 呼び出しタイムアウトも同様に標準失敗レスポンス（`retcode=33001`）を返す

### アカウントフィールド二重互換と send_context

- `call_api` は標準フィールド `account_id` と旧名 `_account_id` の両方を受け付ける（標準名優先）；フレームワーク ApiDSL が自動適応、モジュールコードは `account_id` 推奨
- `Send`/`Recall`/`Edit`/`Batch` 全メソッドが `send_context` を読む：イベントチェーン内では現在のイベント送信元アカウントを自動使用；`Using()` 明示指定アカウントが優先

### イベントフィールド注入

- 全イベントに `self.account_id`（送信元アカウント名）を注入；マルチアカウントモードでイベントは送信元アカウントへ正しく回路由
- 全イベントは `onebot12_raw_type` フィールドを必須含有（元イベントタイプ、イベント変換規範準拠）
- 絵文字/ステッカーセグメント名は `onebot12_sticker`（`.Sticker()` メソッドが内部でこのセグメントを送信）

### エラーコード規範

| retcode | 意味 | トリガーシナリオ |
|---------|------|----------|
| 0 | 成功 | アクション実行成功 |
| 33001 | ネットワークエラー | アカウント未接続、接続切断、API 呼び出しタイムアウト |
| 10002 | 非対応アクション | バックエンドが対応しないアクション要求 |
| 10003 | パラメータエラー | 必須パラメータ欠落 |

> バックエンドが返す生レスポンスデータは `onebot12_raw` フィールドに保持。

---
## 標準 Api アクション（Api DSL）

Api DSL はデフォルトで OB12 標準アクション名を直接 call_api に委譲（名前マッピング不要）；実際の対応範囲はバックエンドの get_supported_actions と実レスポンスに準拠：

```python
from ErisPulse import sdk
ob12 = sdk.adapter.get("onebot12")

result = await ob12.Api.get_self_info()
result = await ob12.Api.get_friend_list()
await ob12.Api.delete_message(message_id="MSG_ID")

# アカウント指定（マルチアカウント）
result = await ob12.Api.Using("main").get_self_info()

# プラットフォーム拡張アクション
result = await ob12.Api.call("extend_action", param=1)
```

> SDK にメソッドが存在してもバックエンドがそのアクションを実装済みとは限らない；非対応アクションはバックエンドのエラーを透過して返す。

### メタアクションとアクション宣言（ローカル応答）

`get_status` / `get_version` / `get_supported_actions` はアダプターがローカル応答（Api DSL と call_api で一致、アカウント接続に依存しない）：

| アクション | data セマンティクス |
|------|-----------|
| `get_status` | `good`：いずれかのアカウントがオンライン；`bots`：アカウントごと `self{platform, user_id}`（bot_id 未識別時は空文字列）と `online`（実行中かつ WS 接続未切断） |
| `get_version` | `impl=ErisPulse-OneBot12Adapter`、`version=アダプターバージョン`、`onebot_version=12` |
| `get_supported_actions` | ソート済みアクション名配列、ローカル応答のメタアクション（上記 3 つ）のみ列挙 |

透過セマンティクス（宣言に列挙しない）：その他の OB12 標準アクション名はそのままサーバーへ転送；プロトコルはサーバーが全標準アクションに対応することを期待し、実際のカバー範囲は接続先サーバー実装に依存；サーバー非対応アクションはその元エラーコードを返す（アダプターは 10002 を代答しない）。`send_message` は Send DSL 経由で送信。

---

## リクエスト操作（Request DSL）

Request DSL はバックエンド拡張アクション `handle_quick_request` に委譲。これは OneBot12 標準アクションではない；友達リクエストとグループ招待の承認/拒否はバックエンドがこの拡張を実装した場合のみ対応：

### Event 便利メソッド

```python
from ErisPulse.Core.Event import request

@request.on_friend_request()
async def handle_friend_request(event):
    if event.get("platform") != "onebot12":
        return
    comment = event.get("comment", "")
    if comment == "passphrase":
        await event.approve()      # 承認
    else:
        await event.reject()       # 拒否
```

### Request DSL の手動呼び出し

```python
await ob12.Request("request_flag").accept()
await ob12.Request("request_flag").reject()
await ob12.Request("request_flag").Using("main").accept()
```

---
## 対応メッセージ送信タイプ

すべての送信メソッドはチェーン構文で実装、例：

```python
from ErisPulse.Core import adapter
onebot12 = adapter.get("onebot12")

# デフォルトアカウントで送信
await onebot12.Send.To("group", group_id).Text("Hello World!")

# 特定アカウントで送信
await onebot12.Send.To("group", group_id).Account("main").Text("メインアカウントからのメッセージ")
```

### 大文字小文字非依存呼び出し

すべての送信メソッドとチェーン修飾メソッドは大文字小文字非依存呼び出しに対応；アダプターが正しい標準メソッド名へ自動マッピング：

```python
# 以下の呼び出し形式はすべて等価
await onebot12.Send.To("user", 123).Text("hello")
await onebot12.Send.To("user", 123).text("hello")
await onebot12.Send.To("user", 123).TEXT("hello")

# チェーン修飾メソッドも同様に対応
await onebot12.Send.To("group", 123).At(456).Text("hello")
await onebot12.Send.To("group", 123).at(456).TEXT("hello")
await onebot12.Send.To("group", 123).AT(456).text("hello")
```

### 非対応メソッド呼び出し

存在しないメソッドを呼び出すと、アダプターは例外を送出せずフレンドリーなテキスト提示を返す：

```python
# 非対応メソッドを呼び出し
result = await onebot12.Send.To("user", 123).UnsupportedMethod("test")

# 返される結果は送信されたテキストメッセージ
# メッセージ内容: [非対応送信タイプ] メソッド名: UnsupportedMethod, 引数: [args[0]: 'test']
```

### 基本メッセージタイプ

- `.Text(text: str)`：プレーンテキストメッセージ送信
- `.Image(file: Union[str, bytes], filename: str = "image.png")`：画像メッセージ送信（URL・Base64・bytes 対応）
- `.Audio(file: Union[str, bytes], filename: str = "audio.ogg")`：音声メッセージ送信
- `.Voice(file: Union[str, bytes], filename: str = "voice.ogg")`：ボイスメッセージ送信（Audio のエイリアス、OneBot11 互換）
- `.Video(file: Union[str, bytes], filename: str = "video.mp4")`：動画メッセージ送信

### チェーン修飾メソッド（self を返しチェーン呼び出し対応）

- `.At(user_id: Union[str, int])`：@ユーザー（複数回呼び出し可）
- `.AtAll()`：@全員
- `.Reply(message_id: Union[str, int])`：メッセージに返信

### 生メッセージ送信

- `.Raw_ob12(message: Union[Dict, List[Dict]], **kwargs)`：OneBot12 生形式メッセージ送信（命名規範準拠）

### その他メッセージタイプ

- `.Sticker(file_id: str)`：絵文字/ステッカー送信（`onebot12_sticker` セグメント）
- `.Location(latitude: float, longitude: float, title: str = "", content: str = "")`：位置送信

### 管理機能

- `.Recall(message_id: Union[str, int])`：メッセージ撤回
- `.Edit(message_id: Union[str, int], content: Union[str, List[Dict]])`：メッセージ編集
- `.Raw(message_segments: List[Dict])`：ネイティブ OneBot12 メッセージセグメント送信
- `.Batch(target_ids: List[str], message: Union[str, List[Dict]], target_type: str = "user")`：メッセージ一括送信

## OneBot12 標準イベント

OneBot12 アダプターは OneBot12 標準に完全準拠；イベント形式は変換不要でそのままフレームワークへ提出。

### 新特性：元イベントタイプフィールド

`standards/event-conversion.md` 規範に準拠し、全イベントが元イベントタイプフィールド `onebot12_raw_type` を保持：

```python
{
    "id": "event-id",
    "type": "message",              # イベントタイプ
    "onebot12_raw_type": "message", # 元イベントタイプ（type と同じ）
    "detail_type": "private",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "message": [{"type": "text", "data": {"text": "Hello"}}],
    "alt_message": "Hello",
    "time": 1234567890
}
```

### メッセージイベント (Message Events)

```python
# プライベートメッセージ
{
    "id": "event-id",
    "type": "message",
    "onebot12_raw_type": "message",
    "detail_type": "private",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "message": [{"type": "text", "data": {"text": "Hello"}}],
    "alt_message": "Hello",
    "time": 1234567890
}

# グループメッセージ
{
    "id": "event-id",
    "type": "message",
    "onebot12_raw_type": "message",
    "detail_type": "group",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "group_id": "group-id",
    "message": [{"type": "text", "data": {"text": "Hello group"}}],
    "alt_message": "Hello group",
    "time": 1234567890
}
```

### 通知イベント (Notice Events)

```python
# グループメンバー増加
{
    "id": "event-id",
    "type": "notice",
    "onebot12_raw_type": "notice",
    "detail_type": "group_member_increase",
    "self": {"user_id": "bot-id"},
    "group_id": "group-id",
    "user_id": "user-id",
    "operator_id": "operator-id",
    "sub_type": "approve",
    "time": 1234567890
}

# グループメンバー減少
{
    "id": "event-id",
    "type": "notice",
    "onebot12_raw_type": "notice",
    "detail_type": "group_member_decrease",
    "self": {"user_id": "bot-id"},
    "group_id": "group-id",
    "user_id": "user-id",
    "operator_id": "operator-id",
    "sub_type": "leave",
    "time": 1234567890
}
```

### リクエストイベント (Request Events)

```python
# 友達リクエスト
{
    "id": "event-id",
    "type": "request",
    "onebot12_raw_type": "request",
    "detail_type": "friend",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "comment": "申請メッセージ",
    "request_id": "request-flag",
    "flag": "request-flag",
    "time": 1234567890
}

# グループ招待リクエスト
{
    "id": "event-id",
    "type": "request",
    "onebot12_raw_type": "request",
    "detail_type": "group",
    "self": {"user_id": "bot-id"},
    "group_id": "group-id",
    "user_id": "user-id",
    "comment": "申請メッセージ",
    "request_id": "request-flag",
    "flag": "request-flag",
    "sub_type": "invite",
    "time": 1234567890
}
```

### メタイベント (Meta Events)

```python
# ライフサイクルイベント
{
    "id": "event-id",
    "type": "meta_event",
    "onebot12_raw_type": "meta_event",
    "detail_type": "lifecycle",
    "self": {"user_id": "bot-id"},
    "sub_type": "enable",
    "time": 1234567890
}

# ハートビートイベント
{
    "id": "event-id",
    "type": "meta_event",
    "onebot12_raw_type": "meta_event",
    "detail_type": "heartbeat",
    "self": {"user_id": "bot-id"},
    "interval": 5000,
    "status": {"online": true},
    "time": 1234567890
}
```

## 設定オプション

### アカウント設定

各アカウントは以下のオプションを独立して設定：

- `mode`：そのアカウントの動作モード（"server" または "client"）
- `server_path`：Server モードの WebSocket パス
- `server_token`：Server モードの認証 Token（任意）
- `client_url`：Client モードで接続する WebSocket アドレス
- `client_token`：Client モードの認証 Token（任意）
- `enabled`：このアカウントを有効にするか
- `platform`：プラットフォーム識別子、デフォルト "onebot12"
- `implementation`：実装識別子、例 "go-cqhttp"（任意）

### 設定例

```toml
[OneBotv12_Adapter.accounts.main]
mode = "server"
server_path = "/onebot12-main"
server_token = "main_token"
enabled = true
platform = "onebot12"
implementation = "go-cqhttp"

[OneBotv12_Adapter.accounts.backup]
mode = "client"
client_url = "ws://127.0.0.1:3002"
client_token = "backup_token"
enabled = true
platform = "onebot12"
implementation = "shinonome"

[OneBotv12_Adapter.accounts.test]
mode = "client"
client_url = "ws://127.0.0.1:3003"
enabled = false
```

### デフォルト設定

アカウントが未設定の場合、アダプターが自動作成：

```toml
[OneBotv12_Adapter.accounts.default]
mode = "server"
server_path = "/onebot12"
enabled = true
platform = "onebot12"
```

## 送信メソッドの戻り値

### メッセージ送信メソッド
すべてのメッセージ送信メソッド（`.Text()`・`.Image()`・`.Raw_ob12()` など）は `asyncio.Task` オブジェクトを返し、直接 await で送信結果を取得可能：

```python
task = await onebot12.Send.To("group", 123456).Text("Hello")
```

### チェーン修飾メソッド
すべてのチェーン修飾メソッド（`.At()`・`.AtAll()`・`.Reply()` など）は `self` を返し、チェーン呼び出しに対応：

```python
# 複数の修飾メソッドを組み合わせ
await onebot12.Send.To("group", 123456).Reply("msg123").At(789).At(790).Text("テキスト")
```

## API レスポンス標準

アダプターは ErisPulse 標準化戻り値規範（`standards/api-response.md`）に準拠：

```python
# 成功レスポンス
{
    "status": "ok",              // 必須：実行状態
    "retcode": 0,                // 必須：戻りコード（0 は成功）
    "data": {                     // 必須：レスポンスデータ
        "message_id": "123456",
        "time": 1632847927.599013
    },
    "message_id": "123456",       // 必須：メッセージ ID（なければ空文字列）
    "message": "",                // 必須：エラー情報（成功時は空）
    "echo": "1234",               // 任意：リクエストの echo をそのまま返す
    "onebot12_raw": {...}        // 任意：生レスポンスデータ
}

# 失敗レスポンス
{
    "status": "failed",           // 必須：実行状態
    "retcode": 10003,            // 必須：戻りコード（非 0 は失敗）
    "data": None,                // 必須：失敗時は null
    "message_id": "",            // 必須：失敗時は空文字列
    "message": "必須パラメータ欠落",    // 必須：エラー説明
    "echo": "1234",              // 任意：リクエストの echo をそのまま返す
    "onebot12_raw": {...}        // 任意：生レスポンスデータ
}
```

### エラーコード規範

OneBot12 標準エラーコードに準拠：

- **0**：成功
- **1xxxx**：アクション要求エラー
- **2xxxx**：アクションハンドラーエラー
- **3xxxx**：アクション実行エラー（33001 はネットワークタイムアウト）

### マルチアカウント送信構文

```python
# アカウント選択メソッド
await onebot12.Send.Using("main").To("group", 123456).Text("メインアカウントメッセージ")
await onebot12.Send.Using("backup").To("group", 123456).Image("http://example.com/image.jpg")

# API 呼び出し形式
await onebot12.call_api("send_message", account_id="main", 
    detail_type="group", group_id=123456, 
    content=[{"type": "text", "data": {"text": "Hello"}}])
```

## 非同期処理機構

OneBot12 アダプターは非同期ノンブロッキング設計を採用：

1. メッセージ送信はイベント処理ループをブロックしない
2. 複数の並行送信操作を同時実行可能
3. API レスポンスを適時処理
4. WebSocket 接続はアクティブ状態を維持
5. マルチアカウント並行処理、各アカウントは独立実行

## エラー処理

アダプターは完全なエラー処理機構を提供：

1. ネットワーク異常時の自動再接続（アカウントごと独立再接続、30 秒間隔）
2. API 呼び出しタイムアウト処理（固定 30 秒タイムアウト；タイムアウトは `retcode=33001` 標準失敗レスポンスを返す）
3. アカウント未接続/接続切断時、`call_api` は `ConnectionError` を送出せず `retcode=33001` 標準失敗レスポンスを返す
4. 非対応メソッド呼び出しはフレンドリーなテキスト提示を返す

## イベント処理強化

マルチアカウントモードでは全イベントにアカウント情報を自動付与：

```python
{
    "type": "message",
    "onebot12_raw_type": "message",  // 元イベントタイプ
    "detail_type": "private",
    "self": {"user_id": "123456"},  // イベントを送信したアカウント ID（標準フィールド）
    "platform": "onebot12",
    // ... その他イベントフィールド
}
```

## 管理インターフェース

```python
# 全アカウント情報取得
accounts = onebot12.accounts

# アカウント接続状態確認
connection_status = {
    account_id: connection is not None and not connection.closed
    for account_id, connection in onebot12.connections.items()
}

# アカウントの動的有効/無効化（アダプター再起動が必要）
onebot12.accounts["test"].enabled = False
```

## OneBot12 標準特性

### メッセージセグメント標準

OneBot12 は標準化メッセージセグメント形式を使用：

```python
# テキストセグメント
{"type": "text", "data": {"text": "Hello"}}

# 画像セグメント
{"type": "image", "data": {"file_id": "image-id"}}

# メンションセグメント
{"type": "mention", "data": {"user_id": "user-id", "user_name": "Username"}}

# 返信セグメント
{"type": "reply", "data": {"message_id": "msg-id"}}
```

### API 標準

OneBot12 標準 API 規範に準拠：

- `send_message`：メッセージ送信
- `delete_message`：メッセージ撤回
- `edit_message`：メッセージ編集
- `get_message`：メッセージ取得
- `get_self_info`：自身情報取得
- `get_user_info`：ユーザー情報取得
- `get_group_info`：グループ情報取得

## ベストプラクティス

1. **設定管理**：マルチアカウント設定を推奨し、用途の異なるボットを分離管理
2. **エラー処理**：API 呼び出しの戻り状態を必ず確認
3. **メッセージ送信**：適切なメッセージタイプを使用し、非対応メッセージの送信を回避
4. **接続監視**：接続状態を定期確認しサービス可用性を確保
5. **パフォーマンス最適化**：一括送信時は Batch メソッドでネットワークオーバーヘッドを削減
6. **メソッド呼び出し**：標準の大文字始まり命名（例 `.Text()`）を推奨；異なるコーディングスタイル向けに小文字形式も対応（旧バージョンと非互換の可能性あり）
