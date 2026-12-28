"""
Local and cloud deployment entrypoint.
Supports Render (Web Service) and local testing with concurrent aiohttp health check server and Aiogram polling.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import os
import asyncio
from aiohttp import web
import uvicorn
from api.index import app as fastapi_app, bot, dp
from database.db import init_models

async def start_web_server(port: int):
    """Starts a lightweight aiohttp web server for Render health checks."""
    web_app = web.Application()

    async def health_check(request):
        return web.Response(text="Bot is running!")

    web_app.router.add_get("/", health_check)
    web_app.router.add_get("/health", health_check)

    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"[INFO] aiohttp health check server started on 0.0.0.0:{port}")
    return runner

async def run_polling():
    print("[INFO] Initializing database tables...")
    await init_models()

    PORT = int(os.getenv("PORT", 8080))
    runner = await start_web_server(PORT)

    print("[INFO] Starting Biomedical Engineering Council Bot in Polling Mode...")
    # Delete webhook to allow polling
    await bot.delete_webhook(drop_pending_updates=True)

    try:
        await dp.start_polling(bot)
    finally:
        print("[INFO] Cleaning up aiohttp web server...")
        await runner.cleanup()

def run_server():
    port = int(os.getenv("PORT", 8000))
    print(f"[INFO] Starting FastAPI Webhook Server on 0.0.0.0:{port} ...")
    uvicorn.run("api.index:app", host="0.0.0.0", port=port, reload=False)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("server", "webhook"):
        run_server()
    else:
        asyncio.run(run_polling())
