[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# OneBot12平台特性文件

OneBot12Adapter 是基於 OneBot V12 協議構建的適配器，作為 ErisPulse 框架的基線協議適配器。

---

## 文件訊息

- 對應模塊版本: 4.6.6
- 維護者: ErisPulse
- 協議版本: OneBot V12
- 最後更新: 2026-12-11

## 基本資訊

- 平台簡介：OneBot V12 是一個通用的聊天機器人應用接口標準，是ErisPulse框架的基線協議
- 適配器名稱：OneBot12Adapter
- 支持的協議/API版本：OneBot V12
- 多帳戶支持：完全多帳戶架構，支持同時配置和運行多個OneBot12帳戶

## v5 範式更新（4.3.0）

本適配器已完成 v5 範式對齊（增量升級，API 相容）：

- **事件透傳**：後端的 OneBot12 事件由適配器補充來源帳戶和原始資料欄位，不進行 OB11 欄位映射
- **spawn_background 任務歸屬**：Client 模式連線任務改用 Runtime.spawn_background（owner 歸屬，shutdown 自動回收）
- **框架軟依賴**：安裝適配器不再聲明 ErisPulse 硬依賴，避免 pip 解析時調整框架版本；運行時檢測 ErisPulse>=2.7.1 並在版本過低時打日誌提示
- **啟動版本日誌**：初始化時輸出 OneBot12Adapter vX.Y.Z 已加載

已有能力：多帳戶、Api DSL 標準動作名透傳（如 get_self_info）、依賴後端擴展的 Request DSL（event.approve() / event.reject()）、EventMixin、i18n。

## 標準化對齊

本節說明適配器與 ErisPulse 標準化規範對齊的行為。規範詳情參見 SDK 文件《請求操作規範》（`docs/zh-CN/standards/request-action-spec.md`）與《API 響應規範》（`docs/zh-CN/standards/api-response.md`）。

### 請求事件與 Request DSL

- **request_id 保障**：請求事件透傳時保障頂層 `request_id` 欄位（優先原生 `request_id`，OB11 風格實現回退映射 `flag` 欄位；兩者皆無時不合成），供 Request DSL 使用
- **預設帳戶回退**：`Request` DSL（基於 `handle_quick_request` 動作）未顯式 `Using()` 指定帳戶時，回退使用請求事件的來源帳戶（`request_context`），確保事件鏈內 `event.approve()`/`event.reject()` 正確路由

### 發送動作參數

- 普通發送與 `Batch` 均使用 OB12 的 `message` 參數，不使用 `content`。
- SDK 的 `user` / `private` 目標映射為 `detail_type="private"` 和 `user_id`；群聊使用 `group` 和 `group_id`，不會附加不適用的空目標欄位。
- 頻道保留 `detail_type="channel"` 與 `channel_id`，調用方通過 `Raw_ob12(..., guild_id="g1")` 或 `Batch(..., target_type="channel", guild_id="g1")` 提供所屬 guild；後端擴展參數保持透傳。
- 批量發送返回待等待的協程列表，帳戶在創建批次時綁定；調用方可用 `asyncio.gather(*pending)` 等待結果。

### call_api 錯誤處理

- 帳戶未連線或連線已關閉時，`call_api` 不再拋出 `ConnectionError`，而是返回標準失敗響應（`status="failed"`、`retcode=33001`）
- API 調用超時同樣返回標準失敗響應（`retcode=33001`）

### 帳戶欄位雙相容與 send_context

- `call_api` 同時接受標準欄位 `account_id` 與舊欄位名 `_account_id`（標準名優先）；框架 ApiDSL 自動適配，模塊代碼推薦使用 `account_id`
- `Send`/`Recall`/`Edit`/`Batch` 全方法讀取 `send_context`：事件鏈內自動使用當前事件來源帳戶，顯式 `Using()` 指定的帳戶優先

### 事件欄位注入

- 所有事件注入 `self.account_id`（來源帳戶名），多帳戶模式下事件可正確迴路由到來源帳戶
- 所有事件必含 `onebot12_raw_type` 欄位（原始事件類型，符合事件轉換規範）
- 表情包/貼紙訊息段名為 `onebot12_sticker`（`.Sticker()` 方法內部發送該段）

### 錯誤碼規範

| retcode | 含義 | 觸發場景 |
|---------|------|----------|
| 0 | 成功 | 動作執行成功 |
| 33001 | 網路錯誤 | 帳戶未連線、連線已關閉、API 調用超時 |
| 10002 | 不支持的動作 | 後端不支持的動作請求 |
| 10003 | 參數錯誤 | 缺少必要參數 |

> 後端返回的原始響應資料保留在 `onebot12_raw` 欄位。

---
## 標準Api動作（Api DSL）

Api DSL 預設將 OB12 標準動作名直接委託給 call_api（無需名稱映射）；具體支持範圍以後端的 get_supported_actions 和實際響應為準：

```python
from ErisPulse import sdk
ob12 = sdk.adapter.get("onebot12")

result = await ob12.Api.get_self_info()
result = await ob12.Api.get_friend_list()
await ob12.Api.delete_message(message_id="MSG_ID")

# 指定帳戶（多帳戶）
result = await ob12.Api.Using("main").get_self_info()

# 平台擴展動作
result = await ob12.Api.call("extend_action", param=1)
```

> SDK 存在方法不代表後端已實現該動作；不支持的動作由後端返回錯誤並透傳。

### 元動作與動作聲明（本地應答）

`get_status` / `get_version` / `get_supported_actions` 由適配器本地應答（Api DSL 與 call_api 一致，不依賴帳戶連線）：

| 動作 | data 語義 |
|------|-----------|
| `get_status` | `good`：任一帳戶在線；`bots`：每帳戶 `self{platform, user_id}`（bot_id 未識別時為空串）與 `online`（運行中且 WS 連線未關閉） |
| `get_version` | `impl=ErisPulse-OneBot12Adapter`、`version=適配器版本`、`onebot_version=12` |
| `get_supported_actions` | 排序動作名數組，僅列本地應答的元動作（上述 3 個） |

透傳語義（不列入聲明）：其餘 OB12 標準動作名原樣轉發服務端，協議期望服務端支持全部標準動作，實際覆蓋取決於所連線服務端實現；服務端不支持的動作返回其原始錯誤碼（適配器不代答 10002）。`send_message` 經 Send DSL 發送。

---

## 請求操作（Request DSL）

Request DSL 委託後端擴展動作 `handle_quick_request`，它不是 OneBot12 標準動作；僅在後端實現該擴展時支持好友請求與加群邀請的同意/拒絕：

### Event 便捷方法

```python
from ErisPulse.Core.Event import request

@request.on_friend_request()
async def handle_friend_request(event):
    if event.get("platform") != "onebot12":
        return
    comment = event.get("comment", "")
    if comment == "passphrase":
        await event.approve()      # 同意
    else:
        await event.reject()       # 拒絕
```

### 手動調用 Request DSL

```python
await ob12.Request("request_flag").accept()
await ob12.Request("request_flag").reject()
await ob12.Request("request_flag").Using("main").accept()
```

---
## 支持的訊息發送類型

所有發送方法均通過鏈式語法實現，例如：

```python
from ErisPulse.Core import adapter
onebot12 = adapter.get("onebot12")

# 使用預設帳戶發送
await onebot12.Send.To("group", group_id).Text("Hello World!")

# 指定特定帳戶發送
await onebot12.Send.To("group", group_id).Account("main").Text("來自主帳戶的訊息")
```

### 大小寫不敏感調用

所有發送方法和鏈式修飾方法均支持大小寫不敏感調用，適配器會自動映射到正確的標準方法名：

```python
# 以下所有調用方式等價
await onebot12.Send.To("user", 123).Text("hello")
await onebot12.Send.To("user", 123).text("hello")
await onebot12.Send.To("user", 123).TEXT("hello")

# 鏈式修飾方法同樣支持
await onebot12.Send.To("group", 123).At(456).Text("hello")
await onebot12.Send.To("group", 123).at(456).TEXT("hello")
await onebot12.Send.To("group", 123).AT(456).text("hello")
```

### 不支持的方法調用

當調用不存在的方法時，適配器會返回友好的文字提示，而不是拋出異常：

```python
# 調用不支持的方法
result = await onebot12.Send.To("user", 123).UnsupportedMethod("test")

# 返回的結果是發送的文字訊息
# 訊息內容: [不支持的發送類型] 方法名: UnsupportedMethod, 參數: [args[0]: 'test']
```

### 基礎訊息類型

- `.Text(text: str)`：發送純文字訊息
- `.Image(file: Union[str, bytes], filename: str = "image.png")`：發送圖片訊息（支持URL、Base64或bytes）
- `.Audio(file: Union[str, bytes], filename: str = "audio.ogg")`：發送音頻訊息
- `.Voice(file: Union[str, bytes], filename: str = "voice.ogg")`：發送語音訊息（Audio的別名，相容OneBot11）
- `.Video(file: Union[str, bytes], filename: str = "video.mp4")`：發送視頻訊息

### 鏈式修飾方法（返回self支持鏈式調用）

- `.At(user_id: Union[str, int])`：@用戶（可多次調用）
- `.AtAll()`：@全體成員
- `.Reply(message_id: Union[str, int])`：回覆訊息

### 原始訊息發送

- `.Raw_ob12(message: Union[Dict, List[Dict]], **kwargs)`：發送OneBot12原始格式訊息（符合命名規範）

### 其他訊息類型

- `.Sticker(file_id: str)`：發送表情包/貼紙（`onebot12_sticker` 訊息段）
- `.Location(latitude: float, longitude: float, title: str = "", content: str = "")`：發送位置

### 管理功能

- `.Recall(message_id: Union[str, int])`：撤回訊息
- `.Edit(message_id: Union[str, int], content: Union[str, List[Dict]])`：編輯訊息
- `.Raw(message_segments: List[Dict])`：發送原生OneBot12訊息段
- `.Batch(target_ids: List[str], message: Union[str, List[Dict]], target_type: str = "user")`：批量發送訊息

## OneBot12標準事件

OneBot12適配器完全遵循OneBot12標準，事件格式無需轉換，直接提交到框架。

### 新增特性：原始事件類型欄位

符合 `standards/event-conversion.md` 規範，所有事件都會保留原始事件類型欄位 `onebot12_raw_type`：

```python
{
    "id": "event-id",
    "type": "message",              # 事件類型
    "onebot12_raw_type": "message", # 原始事件類型（與type相同）
    "detail_type": "private",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "message": [{"type": "text", "data": {"text": "Hello"}}],
    "alt_message": "Hello",
    "time": 1234567890
}
```

### 訊息事件 (Message Events)

```python
# 私聊訊息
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

# 群聊訊息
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

### 通知事件 (Notice Events)

```python
# 群成員增加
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

# 群成員減少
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

### 請求事件 (Request Events)

```python
# 好友請求
{
    "id": "event-id",
    "type": "request",
    "onebot12_raw_type": "request",
    "detail_type": "friend",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "comment": "申請訊息",
    "request_id": "request-flag",
    "flag": "request-flag",
    "time": 1234567890
}

# 群邀請請求
{
    "id": "event-id",
    "type": "request",
    "onebot12_raw_type": "request",
    "detail_type": "group",
    "self": {"user_id": "bot-id"},
    "group_id": "group-id",
    "user_id": "user-id",
    "comment": "申請訊息",
    "request_id": "request-flag",
    "flag": "request-flag",
    "sub_type": "invite",
    "time": 1234567890
}
```

### 元事件 (Meta Events)

```python
# 生命周期事件
{
    "id": "event-id",
    "type": "meta_event",
    "onebot12_raw_type": "meta_event",
    "detail_type": "lifecycle",
    "self": {"user_id": "bot-id"},
    "sub_type": "enable",
    "time": 1234567890
}

# 心跳事件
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

## 配置選項

### 帳戶配置

每個帳戶獨立配置以下選項：

- `mode`: 該帳戶的運行模式 ("server" 或 "client")
- `server_path`: Server模式下的WebSocket路徑
- `server_token`: Server模式下的認證Token（可選）
- `client_url`: Client模式下要連線的WebSocket地址
- `client_token`: Client模式下的認證Token（可選）
- `enabled`: 是否啟用該帳戶
- `platform`: 平台標識，預設為 "onebot12"
- `implementation`: 實現標識，如 "go-cqhttp"（可選）

### 配置示例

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

### 預設配置

如果未配置任何帳戶，適配器會自動創建：

```toml
[OneBotv12_Adapter.accounts.default]
mode = "server"
server_path = "/onebot12"
enabled = true
platform = "onebot12"
```

## 發送方法返回值

### 訊息發送方法
所有訊息發送方法（如 `.Text()`, `.Image()`, `.Raw_ob12()` 等）均返回一個 `asyncio.Task` 對象，可以直接 await 獲取發送結果：

```python
task = await onebot12.Send.To("group", 123456).Text("Hello")
```

### 鏈式修飾方法
所有鏈式修飾方法（如 `.At()`, `.AtAll()`, `.Reply()`）均返回 `self`，支持鏈式調用：

```python
# 組合使用多個修飾方法
await onebot12.Send.To("group", 123456).Reply("msg123").At(789).At(790).Text("文字")
```

## API響應標準

適配器遵循 ErisPulse 標準化返回規範（`standards/api-response.md`）：

```python
# 成功響應
{
    "status": "ok",              // 必須：執行狀態
    "retcode": 0,                // 必須：返回碼（0表示成功）
    "data": {                     // 必須：響應資料
        "message_id": "123456",
        "time": 1632847927.599013
    },
    "message_id": "123456",       // 必須：訊息ID（無則為空字符串）
    "message": "",                // 必須：錯誤訊息（成功時為空）
    "echo": "1234",               // 可選：原樣返回請求中的echo
    "onebot12_raw": {...}        // 可選：原始響應資料
}

# 失敗響應
{
    "status": "failed",           // 必須：執行狀態
    "retcode": 10003,            // 必須：返回碼（非0表示失敗）
    "data": None,                // 必須：失敗時為null
    "message_id": "",            // 必須：失敗時為空字符串
    "message": "缺少必要參數",    // 必須：錯誤描述
    "echo": "1234",              // 可選：原樣返回請求中的echo
    "onebot12_raw": {...}        // 可選：原始響應資料
}
```

### 錯誤碼規範

遵循 OneBot12 標準錯誤碼：

- **0**: 成功
- **1xxxx**: 動作請求錯誤
- **2xxxx**: 動作處理器錯誤
- **3xxxx**: 動作執行錯誤（33001為網路超時）

### 多帳戶發送語法

```python
# 帳戶選擇方法
await onebot12.Send.Using("main").To("group", 123456).Text("主帳戶訊息")
await onebot12.Send.Using("backup").To("group", 123456).Image("http://example.com/image.jpg")

# API調用方式
await onebot12.call_api("send_message", account_id="main", 
    detail_type="group", group_id=123456, 
    content=[{"type": "text", "data": {"text": "Hello"}}])
```

## 非同步處理機制

OneBot12適配器採用非同步非阻塞設計：

1. 訊息發送不會阻塞事件處理循環
2. 多個並行發送操作可以同時進行
3. API響應能夠及時處理
4. WebSocket連線保持活躍狀態
5. 多帳戶並行處理，每個帳戶獨立運行

## 錯誤處理

適配器提供完善的錯誤處理機制：

1. 網路連線異常自動重連（支持每個帳戶獨立重連，間隔30秒）
2. API調用超時處理（固定30秒超時，超時返回 `retcode=33001` 標準失敗響應）
3. 帳戶未連線/連線已關閉時 `call_api` 返回 `retcode=33001` 標準失敗響應，不再拋出 `ConnectionError`
4. 不支持的方法調用會返回友好的文字提示

## 事件處理增強

多帳戶模式下，所有事件都會自動添加帳戶訊息：

```python
{
    "type": "message",
    "onebot12_raw_type": "message",  // 原始事件類型
    "detail_type": "private",
    "self": {"user_id": "123456"},  // 發送事件的帳戶ID（標準欄位）
    "platform": "onebot12",
    // ... 其他事件欄位
}
```

## 管理接口

```python
# 獲取所有帳戶訊息
accounts = onebot12.accounts

# 檢查帳戶連線狀態
connection_status = {
    account_id: connection is not None and not connection.closed
    for account_id, connection in onebot12.connections.items()
}

# 動態啟用/禁用帳戶（需要重啟適配器）
onebot12.accounts["test"].enabled = False
```

## OneBot12標準特性

### 訊息段標準

OneBot12使用標準化的訊息段格式：

```python
# 文字訊息段
{"type": "text", "data": {"text": "Hello"}}

# 圖片訊息段
{"type": "image", "data": {"file_id": "image-id"}}

# 提及訊息段
{"type": "mention", "data": {"user_id": "user-id", "user_name": "Username"}}

# 回覆訊息段
{"type": "reply", "data": {"message_id": "msg-id"}}
```

### API標準

遵循OneBot12標準API規範：

- `send_message`: 發送訊息
- `delete_message`: 撤回訊息
- `edit_message`: 編輯訊息
- `get_message`: 獲取訊息
- `get_self_info`: 獲取自身訊息
- `get_user_info`: 獲取用戶訊息
- `get_group_info`: 獲取群組訊息

## 最佳實踐

1. **配置管理**: 建議使用多帳戶配置，將不同用途的機器人分開管理
2. **錯誤處理**: 始終檢查API調用的返回狀態
3. **訊息發送**: 使用合適的訊息類型，避免發送不支持的訊息
4. **連線監控**: 定期檢查連線狀態，確保服務可用性
5. **性能優化**: 批量發送時使用Batch方法，減少網路開銷
6. **方法調用**: 推薦使用標準的大駝峰命名（如 `.Text()`），但也支持小寫形式以相容不同編程風格(這種方式可能會不相容舊版本)
