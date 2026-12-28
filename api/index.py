"""
FastAPI application core.
Handles Telegram Webhook updates, Vercel Cron triggers for 72-hour freeze expiry,
health checks, and webhook configuration.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Request, HTTPException, status, Header
from fastapi.responses import JSONResponse
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Update
from config import settings
from database.db import init_models, close_db
from handlers import common, auth, library, lockers, professors, admin, sports
from services.scheduler import cancel_expired_freezes, purge_expired_pending_users

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Aiogram Bot & Dispatcher
bot = Bot(
    token=settings.BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN)
)
dp = Dispatcher()

# Include all modular routers (common first for universal cancel/back)
dp.include_router(common.router)
dp.include_router(auth.router)
dp.include_router(library.router)
dp.include_router(lockers.router)
dp.include_router(professors.router)
dp.include_router(sports.router)
dp.include_router(admin.router)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager to handle startup and shutdown."""
    logger.info("Starting up Biomedical Engineering Student Council Bot...")
    try:
        # Auto-create tables if not present
        await init_models()
    except Exception as e:
        logger.error(f"Database schema initialization warning: {e}")
    yield
    logger.info("Shutting down bot connections...")
    await bot.session.close()
    await close_db()

app = FastAPI(
    title="شورای صنفی مهندسی پزشکی - ربات تلگرام",
    description="FastAPI Serverless core for Biomedical Engineering Student Council Telegram Bot on Vercel",
    version="1.0.0",
    lifespan=lifespan
)

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "online",
        "service": "Biomedical Engineering Student Council Telegram Bot",
        "title": "شورای صنفی دانشکده مهندسی پزشکی",
        "environment": settings.ENVIRONMENT,
        "webhook_url": settings.webhook_url
    }

@app.post("/api/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None)
):
    """
    Telegram Webhook endpoint.
    Validates secret token and processes incoming updates.
    """
    if settings.WEBHOOK_SECRET and x_telegram_bot_api_secret_token != settings.WEBHOOK_SECRET:
        logger.warning("Unauthorized webhook request with invalid secret token.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid secret token"
        )

    try:
        update_data = await request.json()
        update = Update.model_validate(update_data, context={"bot": bot})
        await dp.feed_update(bot=bot, update=update)
        return {"ok": True}
    except Exception as e:
        logger.error(f"Error processing telegram update: {e}", exc_info=True)
        return {"ok": False, "error": str(e)}

@app.api_route("/api/cron", methods=["GET", "POST"])
async def vercel_cron_handler():
    """
    Vercel Cron endpoint.
    Invoked periodically to:
    1. Release expired 72-hour physical book freezes and restore inventory.
    2. Purge pending unverified users whose 48-hour submission deadline has elapsed.
    """
    logger.info("Vercel cron triggered: Checking expired book freezes and 48-hour pending users...")
    try:
        cancelled_freezes = await cancel_expired_freezes(bot)
        purged_users = await purge_expired_pending_users(bot)
        return {
            "status": "success",
            "message": "بررسی خودکار فریزهای کتاب و پالایش کاربران ۴۸ ساعته با موفقیت انجام شد.",
            "cancelled_reservations": cancelled_freezes,
            "purged_pending_users": purged_users
        }
    except Exception as e:
        logger.error(f"Error executing cron job: {e}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"status": "error", "message": str(e)}
        )

@app.get("/api/set_webhook")
async def setup_webhook():
    """Helper endpoint to register the webhook URL and secret token with Telegram"""
    try:
        webhook_info = await bot.get_webhook_info()
        success = await bot.set_webhook(
            url=settings.webhook_url,
            secret_token=settings.WEBHOOK_SECRET,
            drop_pending_updates=True
        )
        return {
            "success": success,
            "webhook_url": settings.webhook_url,
            "previous_webhook_info": webhook_info.model_dump()
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/api/webhook_info")
async def get_webhook_status():
    """Inspect current Telegram webhook status"""
    try:
        info = await bot.get_webhook_info()
        return {"success": True, "webhook_info": info.model_dump()}
    except Exception as e:
        return {"success": False, "error": str(e)}
