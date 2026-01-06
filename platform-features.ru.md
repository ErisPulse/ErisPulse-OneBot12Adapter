[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# Возможности платформы OneBot12

OneBot12Adapter построен на протоколе OneBot V12 и служит базовым протокольным адаптером фреймворка ErisPulse.

---

## Информация о документе

- Версия модуля: 4.6.6
- Сопровождающий: ErisPulse
- Версия протокола: OneBot V12
- Обновлено: 2026-12-11

## Общие сведения

- Платформа: OneBot V12 — общий стандарт интерфейса чат-бот приложений и базовый протокол фреймворка ErisPulse
- Имя адаптера: OneBot12Adapter
- Поддерживаемая версия протокола/API: OneBot V12
- Несколько аккаунтов: полная мультиаккаунтная архитектура; несколько аккаунтов OneBot12 можно настроить и запускать одновременно

## Обновления парадигмы v5 (4.3.0)

Адаптер завершил выравнивание по парадигме v5 (инкрементальное обновление, совместимость API):

- **Прозрачная передача событий**: адаптер добавляет к событиям OneBot12 бэкенда поля исходного аккаунта и сырых данных; сопоставление полей OB11 не выполняется
- **Принадлежность задач spawn_background**: задача подключения режима Client теперь использует Runtime.spawn_background (атрибуция владельца, автоматическая очистка при shutdown)
- **Мягкая зависимость от фреймворка**: установка адаптера больше не объявляет жёсткую зависимость ErisPulse, избегая изменения версии фреймворка при разрешении pip; runtime проверяет ErisPulse>=2.7.1 и логирует подсказку при слишком старой версии
- **Лог версии при запуске**: при инициализации выводится OneBot12Adapter vX.Y.Z загружен

Имеющиеся возможности: несколько аккаунтов, прозрачная передача стандартных имён действий Api DSL (например get_self_info), Request DSL на расширениях бэкенда (event.approve() / event.reject()), EventMixin, i18n.

## Выравнивание по стандарту

Этот раздел описывает соответствие адаптера спецификациям стандартизации ErisPulse. Подробности см. в документах SDK «Спецификация операций запросов» (`docs/zh-CN/standards/request-action-spec.md`) и «Спецификация ответа API» (`docs/zh-CN/standards/api-response.md`).

### События запросов и Request DSL

- **Гарантия request_id**: при прозрачной передаче событий запросов гарантируется поле верхнего уровня `request_id` (приоритет нативного `request_id`; реализации в стиле OB11 откатываются к сопоставлению поля `flag`; при отсутствии обоих ничего не синтезируется), для использования Request DSL
- **Откат к аккаунту по умолчанию**: если в `Request` DSL (на основе действия `handle_quick_request`) аккаунт не задан явно через `Using()`, используется исходный аккаунт события запроса (`request_context`), обеспечивая правильную маршрутизацию `event.approve()`/`event.reject()` в цепочке событий

### Параметры действия отправки

- Обычная отправка и `Batch` используют параметр OB12 `message`, а не `content`.
- Цели SDK `user` / `private` сопоставляются с `detail_type="private"` и `user_id`; групповой чат использует `group` и `group_id`; неприменимые пустые поля цели не добавляются.
- Каналы сохраняют `detail_type="channel"` и `channel_id`; вызывающая сторона задаёт гильдию через `Raw_ob12(..., guild_id="g1")` или `Batch(..., target_type="channel", guild_id="g1")`; параметры расширений бэкенда остаются прозрачными.
- Пакетная отправка возвращает список сопрограмм для ожидания; аккаунт привязывается при создании пакета; вызывающая сторона может ожидать результаты через `asyncio.gather(*pending)`.

### Обработка ошибок call_api

- Когда аккаунт не подключён или соединение закрыто, `call_api` больше не выбрасывает `ConnectionError`, а возвращает стандартный ответ сбоя (`status="failed"`, `retcode=33001`)
- Таймауты вызова API также возвращают стандартный ответ сбоя (`retcode=33001`)

### Двойная совместимость поля аккаунта и send_context

- `call_api` принимает и стандартное поле `account_id`, и старое имя `_account_id` (приоритет стандартного); ApiDSL фреймворка адаптируется автоматически, в коде модулей рекомендуется `account_id`
- Все методы `Send`/`Recall`/`Edit`/`Batch` читают `send_context`: в цепочке событий автоматически используется исходный аккаунт текущего события; аккаунт, явно заданный через `Using()`, приоритетнее

### Внедрение полей событий

- Во все события внедряется `self.account_id` (имя исходного аккаунта); в мультиаккаунтном режиме события корректно маршрутизируются обратно к исходному аккаунту
- Все события обязаны содержать поле `onebot12_raw_type` (исходный тип события, согласно спецификации преобразования событий)
- Сегмент эмодзи/стикера называется `onebot12_sticker` (метод `.Sticker()` внутренне отправляет этот сегмент)

### Спецификация кодов ошибок

| retcode | Значение | Сценарий срабатывания |
|---------|------|----------|
| 0 | Успех | Действие выполнено успешно |
| 33001 | Сетевая ошибка | Аккаунт не подключён, соединение закрыто, таймаут вызова API |
| 10002 | Неподдерживаемое действие | Запрос действия, не поддерживаемого бэкендом |
| 10003 | Ошибка параметра | Отсутствуют обязательные параметры |

> Сырые данные ответа, возвращённые бэкендом, сохраняются в поле `onebot12_raw`.

---
## Стандартные Api-действия (Api DSL)

По умолчанию Api DSL делегирует стандартные имена действий OB12 напрямую call_api (без сопоставления имён); фактическая область поддержки определяется get_supported_actions бэкенда и реальными ответами:

```python
from ErisPulse import sdk
ob12 = sdk.adapter.get("onebot12")

result = await ob12.Api.get_self_info()
result = await ob12.Api.get_friend_list()
await ob12.Api.delete_message(message_id="MSG_ID")

# Указание аккаунта (мультиаккаунт)
result = await ob12.Api.Using("main").get_self_info()

# Действие расширения платформы
result = await ob12.Api.call("extend_action", param=1)
```

> Наличие метода SDK не означает, что бэкенд реализует действие; неподдерживаемые действия возвращают ошибку бэкенда, передаваемую прозрачно.

### Мета-действия и объявление действий (локальный ответ)

`get_status` / `get_version` / `get_supported_actions` отвечаются адаптером локально (согласованно между Api DSL и call_api, независимо от подключения аккаунта):

| Действие | Семантика data |
|------|-----------|
| `get_status` | `good`: любой аккаунт онлайн; `bots`: по аккаунту `self{platform, user_id}` (пустая строка, если bot_id не определён) и `online` (работает и WS-соединение не закрыто) |
| `get_version` | `impl=ErisPulse-OneBot12Adapter`, `version=версия адаптера`, `onebot_version=12` |
| `get_supported_actions` | Отсортированный массив имён действий, только локально отвечаемые мета-действия (3 выше) |

Прозрачная семантика (не включаются в объявление): прочие стандартные имена действий OB12 пересылаются серверу как есть; протокол ожидает поддержки сервером всех стандартных действий, фактическое покрытие зависит от реализации подключённого сервера; неподдерживаемые сервером действия возвращают его исходный код ошибки (адаптер не отвечает 10002 за него). `send_message` отправляется через Send DSL.

---

## Операции запросов (Request DSL)

Request DSL делегирует расширенному действию бэкенда `handle_quick_request`, которое не является стандартным действием OneBot12; одобрение/отклонение запросов дружбы и приглашений в группу поддерживается только при реализации этого расширения бэкендом:

### Удобные методы Event

```python
from ErisPulse.Core.Event import request

@request.on_friend_request()
async def handle_friend_request(event):
    if event.get("platform") != "onebot12":
        return
    comment = event.get("comment", "")
    if comment == "passphrase":
        await event.approve()      # Одобрить
    else:
        await event.reject()       # Отклонить
```

### Ручной вызов Request DSL

```python
await ob12.Request("request_flag").accept()
await ob12.Request("request_flag").reject()
await ob12.Request("request_flag").Using("main").accept()
```

---
## Поддерживаемые типы отправки сообщений

Все методы отправки используют цепочечный синтаксис, например:

```python
from ErisPulse.Core import adapter
onebot12 = adapter.get("onebot12")

# Отправка с аккаунта по умолчанию
await onebot12.Send.To("group", group_id).Text("Hello World!")

# Отправка с указанного аккаунта
await onebot12.Send.To("group", group_id).Account("main").Text("Сообщение с основного аккаунта")
```

### Вызовы без учёта регистра

Все методы отправки и цепочечные модификаторы поддерживают вызовы без учёта регистра; адаптер автоматически сопоставляет их с правильными стандартными именами методов:

```python
# Все следующие формы вызова эквивалентны
await onebot12.Send.To("user", 123).Text("hello")
await onebot12.Send.To("user", 123).text("hello")
await onebot12.Send.To("user", 123).TEXT("hello")

# Цепочечные модификаторы также поддерживают это
await onebot12.Send.To("group", 123).At(456).Text("hello")
await onebot12.Send.To("group", 123).at(456).TEXT("hello")
await onebot12.Send.To("group", 123).AT(456).text("hello")
```

### Вызовы неподдерживаемых методов

При вызове несуществующего метода адаптер возвращает понятную текстовую подсказку вместо выброса исключения:

```python
# Вызов неподдерживаемого метода
result = await onebot12.Send.To("user", 123).UnsupportedMethod("test")

# Возвращаемый результат — отправленное текстовое сообщение
# Содержимое сообщения: [Неподдерживаемый тип отправки] метод: UnsupportedMethod, аргументы: [args[0]: 'test']
```

### Базовые типы сообщений

- `.Text(text: str)`: отправить текстовое сообщение
- `.Image(file: Union[str, bytes], filename: str = "image.png")`: отправить изображение (поддерживаются URL, Base64 или bytes)
- `.Audio(file: Union[str, bytes], filename: str = "audio.ogg")`: отправить аудио-сообщение
- `.Voice(file: Union[str, bytes], filename: str = "voice.ogg")`: отправить голосовое сообщение (псевдоним Audio, совместимость с OneBot11)
- `.Video(file: Union[str, bytes], filename: str = "video.mp4")`: отправить видео-сообщение

### Цепочечные методы-модификаторы (возвращают self для цепочек)

- `.At(user_id: Union[str, int])`: @ пользователя (можно вызывать многократно)
- `.AtAll()`: @ всех
- `.Reply(message_id: Union[str, int])`: ответ на сообщение

### Отправка сырых сообщений

- `.Raw_ob12(message: Union[Dict, List[Dict]], **kwargs)`: отправить сообщение сырого формата OneBot12 (согласно спецификации именования)

### Прочие типы сообщений

- `.Sticker(file_id: str)`: отправить эмодзи/стикер (сегмент `onebot12_sticker`)
- `.Location(latitude: float, longitude: float, title: str = "", content: str = "")`: отправить местоположение

### Функции управления

- `.Recall(message_id: Union[str, int])`: отозвать сообщение
- `.Edit(message_id: Union[str, int], content: Union[str, List[Dict]])`: редактировать сообщение
- `.Raw(message_segments: List[Dict])`: отправить нативные сегменты сообщения OneBot12
- `.Batch(target_ids: List[str], message: Union[str, List[Dict]], target_type: str = "user")`: пакетная отправка сообщений

## Стандартные события OneBot12

Адаптер OneBot12 полностью следует стандарту OneBot12; форматы событий не требуют преобразования и передаются фреймворку напрямую.

### Новая возможность: поле исходного типа события

Согласно спецификации `standards/event-conversion.md`, все события сохраняют поле исходного типа события `onebot12_raw_type`:

```python
{
    "id": "event-id",
    "type": "message",              # тип события
    "onebot12_raw_type": "message", # исходный тип события (совпадает с type)
    "detail_type": "private",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "message": [{"type": "text", "data": {"text": "Hello"}}],
    "alt_message": "Hello",
    "time": 1234567890
}
```

### События сообщений (Message Events)

```python
# Личное сообщение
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

# Групповое сообщение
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

### События уведомлений (Notice Events)

```python
# Добавление участника группы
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

# Удаление участника группы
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

### События запросов (Request Events)

```python
# Запрос дружбы
{
    "id": "event-id",
    "type": "request",
    "onebot12_raw_type": "request",
    "detail_type": "friend",
    "self": {"user_id": "bot-id"},
    "user_id": "user-id",
    "comment": "Сообщение запроса",
    "request_id": "request-flag",
    "flag": "request-flag",
    "time": 1234567890
}

# Запрос приглашения в группу
{
    "id": "event-id",
    "type": "request",
    "onebot12_raw_type": "request",
    "detail_type": "group",
    "self": {"user_id": "bot-id"},
    "group_id": "group-id",
    "user_id": "user-id",
    "comment": "Сообщение запроса",
    "request_id": "request-flag",
    "flag": "request-flag",
    "sub_type": "invite",
    "time": 1234567890
}
```

### Мета-события (Meta Events)

```python
# Событие жизненного цикла
{
    "id": "event-id",
    "type": "meta_event",
    "onebot12_raw_type": "meta_event",
    "detail_type": "lifecycle",
    "self": {"user_id": "bot-id"},
    "sub_type": "enable",
    "time": 1234567890
}

# Событие сердцебиения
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

## Параметры конфигурации

### Конфигурация аккаунта

Каждый аккаунт независимо настраивает следующие параметры:

- `mode`: режим работы аккаунта ("server" или "client")
- `server_path`: путь WebSocket в режиме Server
- `server_token`: Token аутентификации в режиме Server (необязательно)
- `client_url`: адрес WebSocket для подключения в режиме Client
- `client_token`: Token аутентификации в режиме Client (необязательно)
- `enabled`: включён ли этот аккаунт
- `platform`: идентификатор платформы, по умолчанию "onebot12"
- `implementation`: идентификатор реализации, например "go-cqhttp" (необязательно)

### Пример конфигурации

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

### Конфигурация по умолчанию

Если ни один аккаунт не настроен, адаптер создаёт его автоматически:

```toml
[OneBotv12_Adapter.accounts.default]
mode = "server"
server_path = "/onebot12"
enabled = true
platform = "onebot12"
```

## Возвращаемые значения методов отправки

### Методы отправки сообщений
Все методы отправки сообщений (например `.Text()`, `.Image()`, `.Raw_ob12()`) возвращают объект `asyncio.Task`, который можно напрямую await для получения результата отправки:

```python
task = await onebot12.Send.To("group", 123456).Text("Hello")
```

### Цепочечные методы-модификаторы
Все цепочечные методы-модификаторы (например `.At()`, `.AtAll()`, `.Reply()`) возвращают `self`, поддерживая цепочки:

```python
# Комбинация нескольких методов-модификаторов
await onebot12.Send.To("group", 123456).Reply("msg123").At(789).At(790).Text("Текст")
```

## Стандарт ответа API

Адаптер следует стандартизованной спецификации возврата ErisPulse (`standards/api-response.md`):

```python
# Ответ успеха
{
    "status": "ok",              // обязательно: статус выполнения
    "retcode": 0,                // обязательно: код возврата (0 — успех)
    "data": {                     // обязательно: данные ответа
        "message_id": "123456",
        "time": 1632847927.599013
    },
    "message_id": "123456",       // обязательно: ID сообщения (пустая строка, если нет)
    "message": "",                // обязательно: сообщение об ошибке (пусто при успехе)
    "echo": "1234",               // необязательно: echo из запроса возвращается как есть
    "onebot12_raw": {...}        // необязательно: сырые данные ответа
}

# Ответ сбоя
{
    "status": "failed",           // обязательно: статус выполнения
    "retcode": 10003,            // обязательно: код возврата (ненулевой — сбой)
    "data": None,                // обязательно: null при сбое
    "message_id": "",            // обязательно: пустая строка при сбое
    "message": "Отсутствуют обязательные параметры",    // обязательно: описание ошибки
    "echo": "1234",              // необязательно: echo из запроса возвращается как есть
    "onebot12_raw": {...}        // необязательно: сырые данные ответа
}
```

### Спецификация кодов ошибок

Следует стандартным кодам ошибок OneBot12:

- **0**: успех
- **1xxxx**: ошибка запроса действия
- **2xxxx**: ошибка обработчика действия
- **3xxxx**: ошибка выполнения действия (33001 — сетевой таймаут)

### Синтаксис мультиаккаунтной отправки

```python
# Методы выбора аккаунта
await onebot12.Send.Using("main").To("group", 123456).Text("Сообщение основного аккаунта")
await onebot12.Send.Using("backup").To("group", 123456).Image("http://example.com/image.jpg")

# Форма вызова API
await onebot12.call_api("send_message", account_id="main", 
    detail_type="group", group_id=123456, 
    content=[{"type": "text", "data": {"text": "Hello"}}])
```

## Механизм асинхронной обработки

Адаптер OneBot12 использует асинхронный неблокирующий дизайн:

1. Отправка сообщений не блокирует цикл обработки событий
2. Несколько параллельных операций отправки могут выполняться одновременно
3. Ответы API обрабатываются своевременно
4. WebSocket-соединение остаётся активным
5. Мультиаккаунтная параллельная обработка; каждый аккаунт работает независимо

## Обработка ошибок

Адаптер предоставляет полный механизм обработки ошибок:

1. Автоматическое переподключение при сетевых сбоях (независимое переподключение по аккаунтам, интервал 30 секунд)
2. Обработка таймаутов вызова API (фиксированный таймаут 30 секунд; таймаут возвращает стандартный ответ сбоя `retcode=33001`)
3. Когда аккаунт не подключён / соединение закрыто, `call_api` возвращает стандартный ответ сбоя `retcode=33001` вместо выброса `ConnectionError`
4. Вызовы неподдерживаемых методов возвращают понятную текстовую подсказку

## Улучшения обработки событий

В мультиаккаунтном режиме информация об аккаунте автоматически добавляется ко всем событиям:

```python
{
    "type": "message",
    "onebot12_raw_type": "message",  // исходный тип события
    "detail_type": "private",
    "self": {"user_id": "123456"},  // ID аккаунта, отправившего событие (стандартное поле)
    "platform": "onebot12",
    // ... прочие поля события
}
```

## Интерфейс управления

```python
# Получение информации обо всех аккаунтах
accounts = onebot12.accounts

# Проверка статуса подключения аккаунта
connection_status = {
    account_id: connection is not None and not connection.closed
    for account_id, connection in onebot12.connections.items()
}

# Динамическое включение/отключение аккаунта (требует перезапуска адаптера)
onebot12.accounts["test"].enabled = False
```

## Стандартные возможности OneBot12

### Стандарт сегментов сообщения

OneBot12 использует стандартизованные форматы сегментов сообщения:

```python
# Текстовый сегмент
{"type": "text", "data": {"text": "Hello"}}

# Сегмент изображения
{"type": "image", "data": {"file_id": "image-id"}}

# Сегмент упоминания
{"type": "mention", "data": {"user_id": "user-id", "user_name": "Username"}}

# Сегмент ответа
{"type": "reply", "data": {"message_id": "msg-id"}}
```

### Стандарт API

Следует стандартной спецификации API OneBot12:

- `send_message`: отправить сообщение
- `delete_message`: отозвать сообщение
- `edit_message`: редактировать сообщение
- `get_message`: получить сообщение
- `get_self_info`: получить информацию о себе
- `get_user_info`: получить информацию о пользователе
- `get_group_info`: получить информацию о группе

## Лучшие практики

1. **Управление конфигурацией**: рекомендуется мультиаккаунтная конфигурация для раздельного управления ботами разного назначения
2. **Обработка ошибок**: всегда проверяйте статус возврата вызовов API
3. **Отправка сообщений**: используйте подходящие типы сообщений; избегайте отправки неподдерживаемых
4. **Мониторинг соединения**: регулярно проверяйте статус соединения для обеспечения доступности сервиса
5. **Производительность**: используйте метод Batch для массовой отправки, снижая сетевые накладные расходы
6. **Вызовы методов**: рекомендуется стандартное именование PascalCase (например `.Text()`); строчные формы также поддерживаются для разных стилей кодирования (возможна несовместимость со старыми версиями)
