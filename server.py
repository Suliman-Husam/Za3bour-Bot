#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Za3bour-Bot HTTP Server for Render Web Service
-----------------------------------------------
هذا الملف يعمل كنقطة دخول (Entry Point) لتشغيل كل من:
- Discord Bot (باستخدام الكود الموجود في bot.py)
- HTTP Web Server صغير يستمع على المنفذ المطلوب من Render

الهدف: تمكين Render من اكتشاف منفذ مفتوح لتشغيل Web Service.
"""

import os
import asyncio
import logging
from aiohttp import web
from bot import ZaboorBot

# إعدادات التسجيل
logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(asctime)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ============================================================
# 1. معالجات الـ HTTP
# ============================================================

async def handle_root(request):
    """نقطة النهاية الرئيسية."""
    return web.Response(text="Za3bour Bot is online. Use /health for status.")

async def handle_health(request):
    """نقطة نهاية فحص الصحة (Health Check) لـ Render و UptimeRobot."""
    return web.Response(text="OK")

# ============================================================
# 2. تشغيل HTTP Server
# ============================================================

async def run_http_server():
    """
    تشغيل HTTP Server باستخدام aiohttp.
    يستخدم PORT من البيئة (Render) أو قيمة افتراضية للتطوير المحلي.
    يستمع على 0.0.0.0 ليسمح بالوصول من خارج الحاوية.
    """
    app = web.Application()
    app.router.add_get('/', handle_root)
    app.router.add_get('/health', handle_health)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    logger.info(f"✅ Web server started on 0.0.0.0:{port}")
    logger.info("✅ Health endpoint available at /health")
    logger.info("✅ Root endpoint available at /")

    # الحفاظ على الخادم قيد التشغيل (يظل معلقاً)
    await asyncio.Event().wait()

# ============================================================
# 3. نقطة الدخول الرئيسية
# ============================================================

async def main():
    """
    تشغيل كلاً من:
      - HTTP Server (في الخلفية)
      - Discord Bot (في المقدمة)
    في نفس Event Loop لمنع أي تعارض.
    """
    # إنشاء البوت
    bot = ZaboorBot()

    # تشغيل HTTP Server و Discord Bot بالتوازي
    await asyncio.gather(
        run_http_server(),
        bot.start(os.getenv("DISCORD_TOKEN"))
    )

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 تم إيقاف الخدمة بواسطة المستخدم.")
