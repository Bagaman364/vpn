# Telegram VPN Subscription Bot

Бот для агрегации VPN-серверов в единую ссылку-подписку, совместимую с **Hiddify / Sing-box / v2rayNG**.

## Как это работает

```
Администратор добавляет серверы (/add_server)
        ↓
Бот хранит их в SQLite
        ↓
GET /sub/<secret>  →  base64( vless://…\ntrojan://…\n… )
        ↓
Hiddify подтягивает подписку → показывает все серверы → автовыбор
```

## Быстрый старт

```bash
# 1. Клонировать и перейти в папку
git clone <repo> && cd vpn

# 2. Создать .env
cp .env.example .env
# Отредактировать .env: вписать BOT_TOKEN, ADMIN_IDS, BASE_URL, SUB_SECRET

# 3. Установить зависимости
pip install -r requirements.txt

# 4. Запустить
python bot.py
```

## Переменные окружения (.env)

| Переменная      | Описание                                                                 |
|-----------------|--------------------------------------------------------------------------|
| `BOT_TOKEN`     | Токен бота от @BotFather                                                 |
| `ADMIN_IDS`     | Telegram ID администраторов через запятую                                |
| `BASE_URL`      | Публичный адрес сервера (напр. `https://app.railway.app`)                |
| `SUB_SECRET`    | Секрет в URL подписки (сгенерировать: `openssl rand -hex 24`)            |
| `WEB_PORT`      | Порт внутреннего HTTP-сервера (по умолчанию `8080`)                      |
| `DATABASE_PATH` | Путь к SQLite-файлу (по умолчанию `vpn.db`)                              |

## Команды

### Администратор

| Команда | Описание |
|---|---|
| `/add_server <name> <url>` | Добавить сервер (subscription URL или прямой прокси-линк) |
| `/remove_server <id>` | Удалить сервер по ID |
| `/list_servers` | Список всех серверов |
| `/generate_subscription` | Показать ссылку-подписку |
| `/add_user <telegram_id> [username]` | Разрешить доступ сотруднику |
| `/remove_user <telegram_id>` | Закрыть доступ |
| `/list_users` | Список разрешённых пользователей |

### Сотрудник

| Команда | Описание |
|---|---|
| `/get_vpn` | Получить QR-код и ссылку подписки |

## Примеры добавления серверов

```
# Subscription URL от провайдера
/add_server Provider1 https://example.com/sub/xxxxxxxx

# Отдельный VLESS-линк
/add_server MyVless vless://uuid@host:443?...#Server1

# Trojan
/add_server MyTrojan trojan://password@host:443?...#Server2
```

## Развёртывание

### Railway (бесплатно)

1. Создайте проект на [railway.app](https://railway.app)
2. Подключите репозиторий
3. Добавьте переменные окружения из `.env.example`
4. `BASE_URL` = публичный URL, который выдаст Railway
5. Railway автоматически запустит `python bot.py`

### VPS (минимальный, ~$4/мес)

```bash
# Создать systemd-сервис
sudo nano /etc/systemd/system/vpnbot.service
```

```ini
[Unit]
Description=Telegram VPN Bot
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/vpn
EnvironmentFile=/home/ubuntu/vpn/.env
ExecStart=/home/ubuntu/vpn/venv/bin/python bot.py
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now vpnbot
```

> Не забудьте открыть порт `WEB_PORT` в firewall (`ufw allow 8080`), либо настроить Nginx reverse-proxy на 443.
