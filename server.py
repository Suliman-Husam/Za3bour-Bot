#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Za3bour-Bot HTTP Server for Render Web Service

يشغل:
- Discord Bot
- HTTP Server لـ Render
- Discord connectivity test

ويتعامل مع أخطاء Discord المؤقتة مثل 429
بدون كشف التوكن.
"""

import os
import asyncio
import logging

import aiohttp
from aiohttp import web

from bot import ZaboorBot


# ============================================================
# Logging
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(asctime)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger(__name__)


# ============================================================
# HTTP Handlers
# ============================================================

async def handle_root(request):
    return web.Response(
        text="Za3bour Bot is online. Use /health for status."
    )


async def handle_health(request):
    return web.Response(text="OK")


async def handle_discord_test(request):
    """
    اختبار اتصال Render بـ Discord API بدون استخدام Bot Token.
    """

    try:
        logger.info("🔎 Testing connection from Render to Discord...")

        timeout = aiohttp.ClientTimeout(total=15)

        async with aiohttp.ClientSession(
            timeout=timeout
        ) as session:

            async with session.get(
                "https://discord.com/api/v10/users/@me"
            ) as response:

                body = await response.text()

                result = {
                    "status": response.status,
                    "server": response.headers.get("Server"),
                    "cf_ray": response.headers.get("CF-RAY"),
                    "body": body[:500],
                }

                logger.info(
                    f"🔎 Discord test result: HTTP {response.status}"
                )

                return web.json_response(result)

    except asyncio.TimeoutError:

        logger.error(
            "❌ Discord test timed out."
        )

        return web.json_response(
            {
                "status": "timeout",
                "error": "Connection to Discord timed out."
            },
            status=504,
        )

    except Exception as e:

        logger.exception(
            f"❌ Discord test failed: {e}"
        )

        return web.json_response(
            {
                "status": "error",
                "error": str(e),
            },
            status=500,
        )


# ============================================================
# HTTP Server
# ============================================================

async def run_http_server():

    app = web.Application()

    # Basic endpoints
    app.router.add_get("/", handle_root)
    app.router.add_get("/health", handle_health)

    # Discord connectivity test
    app.router.add_get(
        "/discord-test",
        handle_discord_test
    )

    runner = web.AppRunner(app)

    try:

        await runner.setup()

        port = int(
            os.getenv("PORT", "10000")
        )

        site = web.TCPSite(
            runner,
            "0.0.0.0",
            port
        )

        await site.start()

        logger.info(
            f"✅ Web server started on 0.0.0.0:{port}"
        )

        logger.info(
            "✅ Health endpoint available at /health"
        )

        logger.info(
            "✅ Root endpoint available at /"
        )

        logger.info(
            "🔎 Discord test endpoint available at /discord-test"
        )

        # Keep HTTP server alive
        await asyncio.Event().wait()

    finally:

        logger.info(
            "🛑 Shutting down HTTP server..."
        )

        await runner.cleanup()


# ============================================================
# Discord Bot
# ============================================================

async def run_discord_bot():

    token = os.getenv("DISCORD_TOKEN")

    if not token:

        logger.error(
            "❌ DISCORD_TOKEN environment variable is missing."
        )

        return

    bot = ZaboorBot()

    try:

        logger.info(
            "🤖 Starting Discord bot..."
        )

        await bot.start(token)

    except Exception as e:

        logger.exception(
            f"❌ Discord bot stopped with error: {e}"
        )

    finally:

        if not bot.is_closed():

            await bot.close()

        logger.info(
            "🛑 Discord bot connection closed."
        )


# ============================================================
# Main
# ============================================================

async def main():

    logger.info(
        "🚀 Starting Za3bour-Bot service..."
    )

    # Start HTTP server
    http_task = asyncio.create_task(
        run_http_server()
    )

    # Start Discord bot
    discord_task = asyncio.create_task(
        run_discord_bot()
    )

    try:

        done, pending = await asyncio.wait(
            [http_task, discord_task],
            return_when=asyncio.FIRST_EXCEPTION
        )

        for task in done:

            try:

                exception = task.exception()

                if exception:

                    logger.error(
                        f"❌ Service task failed: {exception}"
                    )

            except asyncio.CancelledError:

                pass

    finally:

        for task in pending:

            task.cancel()

        await asyncio.gather(
            *pending,
            return_exceptions=True
        )


# ============================================================
# Entry Point
# ============================================================

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info(
            "🛑 Service stopped by user."
        )
