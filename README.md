
# 𝗥𝗜𝗘𝗡 & 𝗧𝗢𝗨𝗧 — Iris Bot 🖤

Telegram assistant for the **𝗥𝗜𝗘𝗡 & 𝗧𝗢𝗨𝗧** community.

Iris helps administrators manage community members, track statuses and keep moderation workflows organized.

## Tech stack

- Python 3.12
- python-telegram-bot
- PostgreSQL
- Redis
- Docker
- Railway

## Features

- Telegram bot with asynchronous handlers
- Administrator access control
- PostgreSQL database for persistent data
- Redis integration
- Member status management
- Logging and error handling
- Environment-based configuration
- Docker deployment support

## Project structure

```text
.
├── bot/
│   ├── __init__.py
│   ├── cache.py
│   ├── config.py
│   ├── db.py
│   └── handlers.py
├── main.py
├── .env.example
├── .gitignore
├── Dockerfile
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.12 or newer
- Telegram bot token from @BotFather
- Telegram administrator user ID
- PostgreSQL (recommended for persistent storage)
- Redis (optional)

## Environment variables

Create a `.env` file based on `.env.example`.

| Variable | Required | Description |
|---|---|---|
| `BOT_TOKEN` | Yes | Telegram bot token |
| `ADMIN_IDS` | Yes | Administrator Telegram IDs, separated by commas |
| `TARGET_CHAT_ID` | No | ID of the community group |
| `WELCOME_TEXT` | No | Welcome message for new members |
| `DATABASE_URL` | No | PostgreSQL connection URL |
| `REDIS_URL` | No | Redis connection URL |
| `LOG_LEVEL` | No | Logging level, default `INFO` |

Never commit `.env` or publish your bot token.

## Local installation

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the bot:

```bash
python main.py
```

## Docker

Build the image:

```bash
docker build -t rien-tout-iris .
```

Run the container:

```bash
docker run --env-file .env rien-tout-iris
```

## Railway deployment

1. Create a Railway project.
2. Connect this GitHub repository.
3. Add the required environment variables.
4. Add PostgreSQL if persistent storage is needed.
5. Add Redis if caching is needed.
6. Deploy the service.

## Security

- Keep bot tokens and database credentials private.
- Store secrets in environment variables.
- Do not commit `.env` files.
- Restrict administrator commands to authorized Telegram accounts.

---

**𝗥𝗜𝗘𝗡 & 𝗧𝗢𝗨𝗧**

*Community first. Privacy always.* 🖤
