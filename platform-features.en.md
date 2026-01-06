[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# OneBot12 Platform Features

OneBot12Adapter is built on the OneBot V12 protocol and serves as the baseline protocol adapter of the ErisPulse framework.

---

## Document Info

- Module version: 4.6.6
- Maintainer: ErisPulse
- Protocol version: OneBot V12
- Last updated: 2026-12-11

## Overview

- Platform: OneBot V12 is a general chatbot application interface standard and the baseline protocol of the ErisPulse framework
- Adapter name: OneBot12Adapter
- Supported protocol/API version: OneBot V12
- Multi-account: full multi-account architecture; multiple OneBot12 accounts can be configured and run simultaneously

## v5 paradigm updates (4.3.0)

This adapter has completed v5 paradigm alignment (incremental upgrade, API compatible):

- **Event pass-through**: the adapter adds the originating account and raw data fields to backend OneBot12 events; no OB11 field mapping is performed
- **spawn_background task ownership**: the Client-mode connection task now uses Runtime.spawn_background (owner attribution, automatic reclaim on shutdown)
- **Soft framework dependency**: installing the adapter no longer declares a hard ErisPulse dependency, avoiding pip adjusting the framework version during resolution; runtime detects ErisPulse>=2.7.1 and logs a prompt when too old
- **Startup version log**: prints OneBot12Adapter vX.Y.Z loaded at initialization

Existing capabilities: multi-account, Api DSL standard action name pass-through (e.g. get_self_info), Request DSL relying on backend extensions (event.approve() / event.reject()), EventMixin, i18n.

## Standardization alignment

This section describes how the adapter aligns with the ErisPulse standardization specifications. See the SDK documents Request Action Specification (`docs/zh-CN/standards/request-action-spec.md`) and API Response Specification (`docs/zh-CN/standards/api-response.md`) for details.

### Request events and Request DSL

- **request_id guarantee**: when passing through request events the top-level `request_id` field is guaranteed (native `request_id` preferred; OB11-style implementations fall back to mapping the `flag` field; nothing is synthesized when both are absent), for use by the Request DSL
- **Default account fallback**: when the `Request` DSL (based on the `handle_quick_request` action) has no explicit `Using()` account, it falls back to the request event's originating account (`request_context`), ensuring `event.approve()`/`event.reject()` route correctly within the event chain

### Send action parameters

- Both normal sending and `Batch` use the OB12 `message` parameter, not `content`.
- SDK `user` / `private` targets map to `detail_type="private"` and `user_id`; group chat uses `group` and `group_id`; inapplicable empty target fields are not appended.
- Channels keep `detail_type="channel"` and `channel_id`; the caller provides the owning guild via `Raw_ob12(..., guild_id="g1")` or `Batch(..., target_type="channel", guild_id="g1")`; backend extension parameters remain pass-through.
- Batch sending returns a list of coroutines to await; the account is bound when the batch is created; the caller can await results with `asyncio.gather(*pending)`.

### call_api error handling

- When the account is not connected or the connection is closed, `call_api` no longer raises `ConnectionError` but returns a standard failure response (`status="failed"`, `retcode=33001`)
- API call timeouts likewise return a standard failure response (`retcode=33001`)

### Account field dual compatibility and send_context

- `call_api` accepts both the standard field `account_id` and the legacy name `_account_id` (standard name preferred); the framework ApiDSL adapts automatically, module code should use `account_id`
- All `Send`/`Recall`/`Edit`/`Batch` methods read `send_context`: within an event chain the current event's originating account is used automatically; an account explicitly set via `Using()` takes precedence

### Event field injection

- All events inject `self.account_id` (originating account name); in multi-account mode events route back to the originating account correctly
- All events must contain the `onebot12_raw_type` field (original event type, per the event conversion specification)
- The emoji/sticker segment is named `onebot12_sticker` (the `.Sticker()` method sends this segment internally)

### Error code specification

| retcode | Meaning | Trigger scenario |
|---------|------|----------|
| 0 | Success | Action executed successfully |
| 33001 | Network error | Account not connected, connection closed, API call timeout |
| 10002 | Unsupported action | Action request not supported by the backend |
| 10003 | Parameter error | Missing required parameters |

> The raw response data returned by the backend is kept in the `onebot12_raw` field.

---
## Standard Api actions (Api DSL)

By default the Api DSL delegates OB12 standard action names directly to call_api (no name mapping); the actual supported scope is determined by the backend's get_supported_actions and real responses:

```python
from ErisPulse import sdk
ob12 = sdk.adapter.get("onebot12")

result = await ob12.Api.get_self_info()
result = await ob12.Api.get_friend_list()
await ob12.Api.delete_message(message_id="MSG_ID")

# Specify account (multi-account)
result = await ob12.Api.Using("main").get_self_info()

# Platform extension action
result = await ob12.Api.call("extend_action", param=1)
```

> The existence of an SDK method does not mean the backend implements the action; unsupported actions return the backend's error, passed through.

### Meta actions and action declaration (local response)

`get_status` / `get_version` / `get_supported_actions` are answered locally by the adapter (consistent between Api DSL and call_api, independent of account connection):

| Action | data semantics |
|------|-----------|
| `get_status` | `good`: any account online; `bots`: per account `self{platform, user_id}` (empty string when bot_id is unidentified) and `online` (running and WS connection not closed) |
| `get_version` | `impl=ErisPulse-OneBot12Adapter`, `version=adapter version`, `onebot_version=12` |
| `get_supported_actions` | Sorted array of action names, listing only the locally answered meta actions (the 3 above) |

Pass-through semantics (not listed in the declaration): other OB12 standard action names are forwarded to the server as-is; the protocol expects the server to support all standard actions, actual coverage depends on the connected server implementation; actions unsupported by the server return its original error code (the adapter does not answer 10002 on its behalf). `send_message` is sent via the Send DSL.

---

## Request operations (Request DSL)

The Request DSL delegates to the backend extension action `handle_quick_request`, which is not an OneBot12 standard action; approve/reject of friend requests and group invitations is supported only when the backend implements this extension:

### Event convenience methods

```python
from ErisPulse.Core.Event import request

@request.on_friend_request()
async def handle_friend_request(event):
    if event.get("platform") != "onebot12":
        return
    comment = event.get("comment", "")
    if comment == "passphrase":
        await event.approve()      # Approve
    else:
        await event.reject()       # Reject
```

### Calling Request DSL manually

```python
await ob12.Request("request_flag").accept()
await ob12.Request("request_flag").reject()
await ob12.Request("request_flag").Using("main").accept()
```

---
## Supported message sending types

All sending methods use chained syntax, for example:

```python
from ErisPulse.Core import adapter
onebot12 = adapter.get("onebot12")

# Send with the default account
await onebot12.Send.To("group", group_id).Text("Hello World!")

# Send with a specific account
await onebot12.Send.To("group", group_id).Account("main").Text("Message from the main account")
```

### Case-insensitive calls

All sending methods and chain modifiers support case-insensitive calls; the adapter maps them to the correct standard method names automatically:

```python
# All the following call forms are equivalent
await onebot12.Send.To("user", 123).Text("hello")
await onebot12.Send.To("user", 123).text("hello")
await onebot12.Send.To("user", 123).TEXT("hello")

# Chain modifiers likewise support this
await onebot12.Send.To("group", 123).At(456).Text("hello")
await onebot12.Send.To("group", 123).at(456).TEXT("hello")
await onebot12.Send.To("group", 123).AT(456).text("hello")
```

### Unsupported method calls

When a nonexistent method is called, the adapter returns a friendly text prompt instead of raising an exception:

```python
# Call an unsupported method
result = await onebot12.Send.To("user", 123).UnsupportedMethod("test")

# The returned result is the sent text message
# Message content: [Unsupported send type] method: UnsupportedMethod, args: [args[0]: 'test']
```

### Basic message types

- `.Text(text: str)`: send a plain-text message
- `.Image(file: Union[str, bytes], filename: str = "image.png")`: send an image message (URL, Base64 or bytes supported)
- `.Audio(file: Union[str, bytes], filename: str = "audio.ogg")`: send an audio message
- `.Voice(file: Union[str, bytes], filename: str = "voice.ogg")`: send a voice message (alias of Audio, OneBot11 compatible)
- `.Video(file: Union[str, bytes], filename: str = "video.mp4")`: send a video message

### Chain modifier methods (return self for chaining)

- `.At(user_id: Union[str, int])`: @ a user (can be called multiple times)
- `.AtAll()`: @ everyone
- `.Reply(message_id: Union[str, int])`: reply to a message

### Raw message sending

- `.Raw_ob12(message: Union[Dict, List[Dict]], **kwargs)`: send an OneBot12 raw-format message (per the naming specification)

### Other message types

- `.Sticker(file_id: str)`: send an emoji/sticker (`onebot12_sticker` segment)
- `.Location(latitude: float, longitude: float, title: str = "", content: str = "")`: send a location

### Management features

- `.Recall(message_id: Union[str, int])`: recall a message
- `.Edit(message_id: Union[str, int], content: Union[str, List[Dict]])`: edit a message
- `.Raw(message_segments: List[Dict])`: send native OneBot12 message segments
- `.Batch(target_ids: List[str], message: Union[str, List[Dict]], target_type: str = "user")`: batch-send messages

## OneBot12 standard events

The OneBot12 adapter fully follows the OneBot12 standard; event formats need no conversion and are submitted to the framework directly.

### New feature: original event type field

Per the `standards/event-conversion.md` specification, all events keep the original event type field `onebot12_raw_type`:

```python
{
    "id": "event-id",
    "type": "message",              # event type
    "onebot12_raw_type": "message", # original event type (same as type)
    "detail_type": "private",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "message": [{"type": "text", "data": {"text": "Hello"}}],
    "alt_message": "Hello",
    "time": 1234567890
}
```

### Message Events

```python
# Private message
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

# Group message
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

### Notice Events

```python
# Group member increase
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

# Group member decrease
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

### Request Events

```python
# Friend request
{
    "id": "event-id",
    "type": "request",
    "onebot12_raw_type": "request",
    "detail_type": "friend",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "comment": "Request message",
    "request_id": "request-flag",
    "flag": "request-flag",
    "time": 1234567890
}

# Group invitation request
{
    "id": "event-id",
    "type": "request",
    "onebot12_raw_type": "request",
    "detail_type": "group",
    "self": {"user_id": "bot-id"},
    "group_id": "group-id",
    "user_id": "user-id",
    "comment": "Request message",
    "request_id": "request-flag",
    "flag": "request-flag",
    "sub_type": "invite",
    "time": 1234567890
}
```

### Meta Events

```python
# Lifecycle event
{
    "id": "event-id",
    "type": "meta_event",
    "onebot12_raw_type": "meta_event",
    "detail_type": "lifecycle",
    "self": {"user_id": "bot-id"},
    "sub_type": "enable",
    "time": 1234567890
}

# Heartbeat event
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

## Configuration options

### Account configuration

Each account independently configures the following options:

- `mode`: the account's run mode ("server" or "client")
- `server_path`: WebSocket path in Server mode
- `server_token`: authentication Token in Server mode (optional)
- `client_url`: WebSocket address to connect to in Client mode
- `client_token`: authentication Token in Client mode (optional)
- `enabled`: whether to enable this account
- `platform`: platform identifier, default "onebot12"
- `implementation`: implementation identifier, e.g. "go-cqhttp" (optional)

### Configuration example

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

### Default configuration

If no account is configured, the adapter creates one automatically:

```toml
[OneBotv12_Adapter.accounts.default]
mode = "server"
server_path = "/onebot12"
enabled = true
platform = "onebot12"
```

## Sending method return values

### Message sending methods
All message sending methods (e.g. `.Text()`, `.Image()`, `.Raw_ob12()`) return an `asyncio.Task` object that can be awaited directly for the send result:

```python
task = await onebot12.Send.To("group", 123456).Text("Hello")
```

### Chain modifier methods
All chain modifier methods (e.g. `.At()`, `.AtAll()`, `.Reply()`) return `self`, supporting chaining:

```python
# Combine multiple modifier methods
await onebot12.Send.To("group", 123456).Reply("msg123").At(789).At(790).Text("Text")
```

## API response standard

The adapter follows the ErisPulse standardized return specification (`standards/api-response.md`):

```python
# Success response
{
    "status": "ok",              // required: execution status
    "retcode": 0,                // required: return code (0 means success)
    "data": {                     // required: response data
        "message_id": "123456",
        "time": 1632847927.599013
    },
    "message_id": "123456",       // required: message ID (empty string if none)
    "message": "",                // required: error message (empty on success)
    "echo": "1234",               // optional: echo from the request returned as-is
    "onebot12_raw": {...}        // optional: raw response data
}

# Failure response
{
    "status": "failed",           // required: execution status
    "retcode": 10003,            // required: return code (non-zero means failure)
    "data": None,                // required: null on failure
    "message_id": "",            // required: empty string on failure
    "message": "Missing required parameters",    // required: error description
    "echo": "1234",              // optional: echo from the request returned as-is
    "onebot12_raw": {...}        // optional: raw response data
}
```

### Error code specification

Follows the OneBot12 standard error codes:

- **0**: success
- **1xxxx**: action request error
- **2xxxx**: action handler error
- **3xxxx**: action execution error (33001 is network timeout)

### Multi-account sending syntax

```python
# Account selection methods
await onebot12.Send.Using("main").To("group", 123456).Text("Main account message")
await onebot12.Send.Using("backup").To("group", 123456).Image("http://example.com/image.jpg")

# API call form
await onebot12.call_api("send_message", account_id="main", 
    detail_type="group", group_id=123456, 
    content=[{"type": "text", "data": {"text": "Hello"}}])
```

## Asynchronous processing

The OneBot12 adapter uses an asynchronous non-blocking design:

1. Message sending does not block the event handling loop
2. Multiple concurrent send operations can proceed simultaneously
3. API responses are handled promptly
4. The WebSocket connection stays active
5. Multi-account concurrent processing; each account runs independently

## Error handling

The adapter provides a complete error handling mechanism:

1. Automatic reconnection on network errors (per-account independent reconnection, 30-second interval)
2. API call timeout handling (fixed 30-second timeout; timeout returns the `retcode=33001` standard failure response)
3. When the account is not connected / the connection is closed, `call_api` returns the `retcode=33001` standard failure response instead of raising `ConnectionError`
4. Unsupported method calls return a friendly text prompt

## Event handling enhancements

In multi-account mode, account information is added to all events automatically:

```python
{
    "type": "message",
    "onebot12_raw_type": "message",  // original event type
    "detail_type": "private",
    "self": {"user_id": "123456"},  // account ID that emitted the event (standard field)
    "platform": "onebot12",
    // ... other event fields
}
```

## Management interface

```python
# Get all account info
accounts = onebot12.accounts

# Check account connection status
connection_status = {
    account_id: connection is not None and not connection.closed
    for account_id, connection in onebot12.connections.items()
}

# Dynamically enable/disable an account (requires adapter restart)
onebot12.accounts["test"].enabled = False
```

## OneBot12 standard features

### Message segment standard

OneBot12 uses standardized message segment formats:

```python
# Text segment
{"type": "text", "data": {"text": "Hello"}}

# Image segment
{"type": "image", "data": {"file_id": "image-id"}}

# Mention segment
{"type": "mention", "data": {"user_id": "user-id", "user_name": "Username"}}

# Reply segment
{"type": "reply", "data": {"message_id": "msg-id"}}
```

### API standard

Follows the OneBot12 standard API specification:

- `send_message`: send a message
- `delete_message`: recall a message
- `edit_message`: edit a message
- `get_message`: get a message
- `get_self_info`: get self info
- `get_user_info`: get user info
- `get_group_info`: get group info

## Best practices

1. **Configuration management**: use multi-account configuration to manage bots for different purposes separately
2. **Error handling**: always check the return status of API calls
3. **Message sending**: use appropriate message types; avoid sending unsupported messages
4. **Connection monitoring**: check connection status regularly to ensure service availability
5. **Performance**: use the Batch method for bulk sending to reduce network overhead
6. **Method calls**: the standard PascalCase naming (e.g. `.Text()`) is recommended; lowercase forms are also supported for different coding styles (this may be incompatible with older versions)
