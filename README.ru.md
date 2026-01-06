[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-OneBot12Adapter" />

# ErisPulse-OneBot12Adapter

**Адаптер ErisPulse для OneBot 12 — базовый протокол, мультиаккаунт и два режима**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

Адаптер базового протокола OneBot V12 для фреймворка [ErisPulse](https://github.com/ErisPulse/ErisPulse/), поддерживает несколько аккаунтов и двухрежимную работу Server/Client.

## Установка

```bash
epsdk install OneBot12Adapter
```

## Настройка

Добавьте в `config/config.toml`:

```toml
[OneBotv12_Adapter.accounts.main]
bot_id = "Bot ID"
mode = "server"
server_path = "/onebot12"
server_token = ""
enabled = true

# Пример режима Client
[OneBotv12_Adapter.accounts.backup]
bot_id = "Another Bot ID"
mode = "client"
client_url = "ws://127.0.0.1:3002"
client_token = ""
enabled = true
```

### Поля конфигурации

| Поле | Тип | Обязательно | Описание |
|-------|------|----------|-------------|
| `bot_id` | string | Да | ID бота, используется для маршрутизации SDK |
| `mode` | string | Нет | Режим: `server` (пассивный) или `client` (активный), по умолчанию `server` |
| `server_path` | string | Нет | WS-путь режима Server, по умолчанию `/onebot12` |
| `server_token` | string | Нет | Token аутентификации режима Server |
| `client_url` | string | Нет | WS-адрес режима Client, по умолчанию `ws://127.0.0.1:3001` |
| `client_token` | string | Нет | Token аутентификации режима Client |
| `enabled` | bool | Нет | Включён ли (по умолчанию true) |
| `platform` | string | Нет | Идентификатор платформы, по умолчанию `onebot12` |
| `implementation` | string | Нет | Идентификатор реализации (например `go-cqhttp`) |

## Быстрый старт

```python
from ErisPulse import sdk
from ErisPulse.Core.Event import command, message

@command("hello")
async def hello_handler(event):
    await event.reply("Привет от OneBot12!")

async def main():
    await sdk.run(keep_running=True)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
```

## Отправка сообщений

```python
onebot12 = sdk.adapter.get("onebot12")

# Текстовые сообщения
await onebot12.Send.To("user", "123456").Text("Hello!")
await onebot12.Send.To("group", "789012").Text("Групповое сообщение")

# Медиа-сообщения
await onebot12.Send.To("user", "123456").Image("file_id_or_url")
await onebot12.Send.To("user", "123456").Video("file_id_or_url")
await onebot12.Send.To("user", "123456").Audio("file_id_or_url")

# Отправка bytes
with open("image.png", "rb") as f:
    await onebot12.Send.To("user", "123456").Image(f.read())

# Местоположение
await onebot12.Send.To("group", "789012").Location(39.9042, 116.4074, title="Пекин")
```

### Цепочечные модификаторы

```python
# @пользователь
await onebot12.Send.To("group", "789012").At("123456").Text("Hello!")

# @все
await onebot12.Send.To("group", "789012").AtAll().Text("Объявление!")

# Ответ на сообщение
await onebot12.Send.To("group", "789012").Reply("msg_id").Text("Текст ответа")

# Комбинированное использование
await onebot12.Send.To("group", "789012").Reply("msg_id").At("123456").Text("Ответ и @упоминание")
```

### Отправка с указанного аккаунта

```python
# Using задаёт аккаунт
await onebot12.Send.Using("backup").To("user", "123456").Text("От аккаунта backup")
```

### Операции с сообщениями

```python
# Отзыв
await onebot12.Send.To("group", "789012").Recall("message_id")

# Редактирование
await onebot12.Send.To("group", "789012").Edit("message_id", "Новое содержимое")

# Исходные сегменты сообщения OB12
await onebot12.Send.To("group", "789012").Raw_ob12([
    {"type": "text", "data": {"text": "Hello"}},
    {"type": "image", "data": {"file_id": "xxx"}}
])
```

## Режимы работы

### Режим Server (по умолчанию)

Запускает WS-сервер, ожидающий подключения клиентов реализации OneBot12. Подходит для сценариев, где несколько клиентов подключаются к одному серверу.

### Режим Client

Активно подключается к реализации OneBot12. Поддерживает автопереподключение (интервал 30 секунд).

## Обработка событий

Адаптер OneBot12 передаёт события стандартного формата напрямую, без преобразования. Используйте стандартные обработчики событий ErisPulse:

```python
from ErisPulse.Core.Event import message, notice, request, meta

@message.on_message()
async def handle_message(event):
    text = event.get_text()
    user_id = event.get_user_id()
    group_id = event.get_group_id()
    await event.reply(f"Получено: {text}")

@notice.on_group_increase()
async def handle_member_increase(event):
    group_id = event.get_group_id()
    user_id = event.get_user_id()
    await event.reply(f"Добро пожаловать {user_id} в группу!")

@request.on_friend_request()
async def handle_friend_request(event):
    user_id = event.get_user_id()
    comment = event.get_comment()
```

### Поля расширения событий

Ко всем событиям автоматически добавляется поле `onebot12_raw_type` для сохранения исходного типа события.

## Вызовы API

```python
# Прямой вызов API
resp = await onebot12.call_api(
    "get_user_info",
    _account_id="main",
    user_id="123456"
)

# Получение информации о себе
info = await onebot12.call_api("get_self_info", _account_id="main")
```

### Формат ответа

```python
# Успех
{"status": "ok", "retcode": 0, "data": {...}, "message_id": "xxx", "message": ""}

# Сбой
{"status": "failed", "retcode": 10003, "data": None, "message_id": "", "message": "Описание ошибки"}
```

## Ссылки

- [Основной репозиторий ErisPulse](https://github.com/ErisPulse/ErisPulse/)
- [Документация протокола OneBot V12](https://12.onebot.dev/)
