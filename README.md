# Biomedical Engineering Student Council Telegram Bot

Modular Telegram bot for managing university student council services — student verification, library book loans, locker allocation & weighted lottery, professor pamphlet archives, and sports session registration — built with **Aiogram 3**, **SQLAlchemy 2 (async)**, **FastAPI / aiohttp**, and **Neon PostgreSQL**.

> **Open-source note:** All real credentials, payment details, admin IDs, and student records have been stripped from this repository. Configure your own values via environment variables (see [`.env.example`](.env.example)).

---

## Features

- **Student Verification (`/start`)**: Collects full name, student ID, and ID card photo, then routes approval/rejection inline controls to configured council admins.
- **Library Module**: Hierarchical course/subject catalog, digital PDF delivery from a private Telegram storage channel, 72-hour physical reservation holds, automatic expiry cleanup, and unreturned-book borrowing guards.
- **Locker & Weighted Lottery Module**: Single and pair registrations (2x weighted sampling without replacement via Efraimidis–Spirakis), reserve waitlist promotion, receipt submission and verification, settlement tracking, and RTL Excel export (`openpyxl`).
- **Professor Pamphlets Archive**: Organizes course notes and PDFs by professor using a private Telegram channel as object storage (`copy_message`).
- **Sports Registration Module**: Manages session capacity, registrations, and payment receipt verification.
- **Role-Based Admin Panel**:
  - **Head Admins (`ADMIN_IDS`)**: Full access (library, lockers, sports, pamphlets, user verification, settlement lookup, broadcast).
  - **Locker & Auth Sub-Admins (`LOCKER_ADMIN_IDS`)**: Scoped access to student verification and locker management.

---

## Project Architecture

```text
bme_bot/
├── api/
│   └── index.py            # FastAPI app (webhook endpoint, cron handler, health checks)
├── database/
│   ├── db.py               # Async SQLAlchemy engine, session factory, schema initializer
│   └── models.py           # ORM models (User, Book, BookLoan, Locker, LockerApplication, ...)
├── handlers/
│   ├── common.py           # Global cancel/back handlers and unified search
│   ├── auth.py             # Onboarding, ID validation, verification flow
│   ├── library.py          # Library catalog, digital downloads, physical reservations
│   ├── lockers.py          # Locker applications, receipt upload, settlement requests
│   ├── professors.py       # Pamphlet browsing and admin uploads
│   ├── sports.py           # Sports session registrations and approvals
│   └── admin.py            # Role-filtered admin panels, lottery controls, broadcasts
├── keyboards/
│   └── keyboards.py        # Inline and reply keyboards
├── services/
│   ├── lottery.py          # Weighted lottery preview, confirmation, and waitlist promotion
│   ├── scheduler.py        # 72-hour book freeze expiry and 48-hour pending user purge
│   └── export.py           # RTL Excel (.xlsx) report exporter
├── scripts/                # One-off init, migration, and local verification utilities
├── config.py               # Environment-driven configuration (Pydantic Settings)
├── main.py                 # Entrypoint: Aiogram polling + aiohttp health server (or webhook)
├── requirements.txt        # Python dependencies
├── .env.example            # Safe environment variable template
└── vercel.json             # Optional Vercel serverless configuration
```

---

## Environment Variables

Copy `.env.example` to `.env` for local development (or set these variables in your host dashboard):

| Variable | Required | Default | Description |
| --- | :---: | --- | --- |
| `BOT_TOKEN` | Yes | `""` | Telegram bot token from `@BotFather`. |
| `DATABASE_URL` | Yes | `""` | Neon PostgreSQL connection string (`postgresql://...` or `postgresql+asyncpg://...`). |
| `ADMIN_IDS` | Yes | `""` | Comma-separated Telegram user IDs for Head/Super Admins. |
| `LOCKER_ADMIN_IDS` | No | `""` | Comma-separated Telegram user IDs for Locker & Auth Sub-Admins. |
| `PAYMENT_CARD_NUMBER` | No | `0000-0000-0000-0000` | Bank card number shown to locker lottery winners. |
| `PAYMENT_CARD_OWNER` | No | `نام صاحب حساب` | Bank card holder name shown to locker lottery winners. |
| `LOCKER_PRICE` | No | `۲۳۰,۰۰۰ تومان` | Display label for locker rental fee. |
| `STORAGE_CHANNEL_ID` | Yes* | `0` | Private Telegram storage channel ID (starts with `-100`). Add the bot as channel admin. |
| `WEBHOOK_SECRET` | Webhook | `change_me_...` | Secret token verified via `X-Telegram-Bot-Api-Secret-Token`. |
| `WEBHOOK_HOST` | Webhook | `https://your-service.onrender.com` | Public base URL of your deployment. |
| `WEBHOOK_PATH` | No | `/api/webhook` | Path for Telegram webhook endpoint. |
| `ENVIRONMENT` | No | `production` | Runtime mode (`development` or `production`). |
| `NEON_API_KEY` | No | `""` | Optional; used only by `scripts/setup_neon_env.py`. |
| `ADMIN_TELEGRAM_ID` | Legacy | `0` | Optional single Head Admin ID (combined with `ADMIN_IDS`). |
| `LOCKER_AUTH_ADMIN_ID` | Legacy | `0` | Optional single Sub-Admin ID (combined with `LOCKER_ADMIN_IDS`). |

\* Required for uploading and serving PDFs/digital books from the storage channel.

---

## Local Development

1. **Install dependencies** (Python 3.11+ recommended):
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. **Create `.env`** from `.env.example` and populate your own credentials:
   ```bash
   cp .env.example .env
   ```
3. **Initialize the database schema** (optional — `main.py` also runs `init_models()` on startup):
   ```bash
   python scripts/init_db.py
   ```
4. **Run the bot**:
   - **Polling mode** (includes health check HTTP server on `PORT`, default `8080`):
     ```bash
     python main.py
     ```
   - **Webhook mode** (FastAPI / Uvicorn on `PORT`, default `8000`):
     ```bash
     python main.py server
     ```

---

## Deployment on Render + Neon

### 1. Create a Neon PostgreSQL Database
1. Sign in to [Neon](https://neon.tech) and create a new project/database.
2. Copy the **pooled** connection string from the Neon dashboard (starts with `postgresql://...` with `sslmode=require`).
3. `config.py` automatically normalizes `postgresql://` / `postgres://` to `postgresql+asyncpg://` and converts `sslmode=require` to `ssl=require` for `asyncpg`.

### 2. Deploy the Bot on Render
1. Push your sanitized repository to GitHub/GitLab.
2. In the [Render Dashboard](https://dashboard.render.com), choose **New → Web Service** and connect the repository.
3. Configure the service:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command (polling + health check):** `python main.py`
     *(Render expects an open HTTP port on Web Services; `main.py` automatically runs a lightweight `aiohttp` health server on `$PORT` at `/` and `/health` alongside Aiogram polling.)*
   - **Alternative Start Command (webhook mode):** `python main.py server`
4. Under **Environment**, add the variables from `.env.example` (`BOT_TOKEN`, `DATABASE_URL`, `ADMIN_IDS`, `LOCKER_ADMIN_IDS`, `PAYMENT_CARD_NUMBER`, `PAYMENT_CARD_OWNER`, `LOCKER_PRICE`, `STORAGE_CHANNEL_ID`, `WEBHOOK_SECRET`, `WEBHOOK_HOST`, `ENVIRONMENT`).
5. Click **Create Web Service**. Render will install dependencies, initialize database tables via `init_models()`, bind the health check server, and start the bot.
6. *(Webhook mode only)* Once live, trigger `https://<your-render-service>.onrender.com/api/set_webhook` once to register the webhook URL and secret token with Telegram.

### Optional: Periodic Cleanup Tasks
To automatically release expired 72-hour physical book reservations and purge stale unverified accounts in polling deployments, schedule an external HTTP ping to `/api/cron` (when running in webhook mode) or invoke `services.scheduler` functions on a cron job. `vercel.json` is also retained for optional serverless deployment on Vercel.

---

## Security & Open-Source Hygiene

- Never commit `.env`, database backups (`.sql` / `*backup*.json`), spreadsheets (`.xlsx` / `.csv`), PDFs, or SQLite files — all are blocked by `.gitignore`.
- Make the private storage channel accessible only to council admins and the bot itself.
- Rotate `BOT_TOKEN`, `DATABASE_URL` password, `NEON_API_KEY`, and `WEBHOOK_SECRET` immediately if they were ever exposed in a previous commit or shared doc.
