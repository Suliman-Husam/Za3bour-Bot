#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Za3bour Health Server.

- Serves a /health endpoint on port 10000 (used by Render / UptimeRobot).
- When executed as `python server.py`, it ALSO starts the Discord bot
  (see the __main__ block at the bottom) so the process does not exit early.
- When imported by bot.py (as the module `server`), it only starts the
  health-check thread; bot.py handles the Discord bot itself.
- Uses sys-level shared state so that /health reports correct values in
  both load paths (running `python server.py` and bot.py importing `server`).
"""

from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import os
import json
import sys

# ------------------------------------------------------------------
# Shared health state — kept on the `sys` module so that BOTH module
# instances (__main__ and server) share the exact same dict when
# server.py ends up being loaded twice.
# ------------------------------------------------------------------
if not hasattr(sys, "_za3bour_health_refs"):
    sys._za3bour_health_refs = {"db_ok": False, "bot_ready": False}


def set_db_status(ok: bool):
    sys._za3bour_health_refs["db_ok"] = bool(ok)


def set_bot_ready(ok: bool):
    sys._za3bour_health_refs["bot_ready"] = bool(ok)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/health", "/healthz", "/"):
            refs = sys._za3bour_health_refs
            payload = {
                "status": "ok",
                "bot_ready": refs["bot_ready"],
                "db_ok": refs["db_ok"],
                "env_db_url": bool(os.getenv("DATABASE_URL")),
            }
            self._send(200, json.dumps(payload).encode("utf-8"),
                       "application/json; charset=utf-8")
            return
        self._send(200, b'Bot is running!')

    def log_message(self, *args, **kwargs):
        # Silence default access logs
        return


# ------------------------------------------------------------------
# Health check thread — started exactly once, guarded by a sys flag.
# This prevents "Address already in use" when server.py is loaded
# twice (as __main__ and as `server`).
# ------------------------------------------------------------------
if not getattr(sys, "_za3bour_health_started", False):
    sys._za3bour_health_started = True

    def run_server():
        port = int(os.getenv("PORT", "10000"))
        try:
            server = HTTPServer(('0.0.0.0', port), Handler)
        except OSError as exc:
            print(f"[HEALTH] could not bind port {port}: {exc}", flush=True)
            return
        print(f"[HEALTH] listening on 0.0.0.0:{port}", flush=True)
        server.serve_forever()

    threading.Thread(target=run_server, daemon=True).start()


# ------------------------------------------------------------------
# Direct execution: `python server.py`
# In this mode we ALSO start the bot in the foreground so that the
# Python process does NOT exit immediately.
# ------------------------------------------------------------------
if __name__ == "__main__":
    import asyncio
    import logging

    logging.basicConfig(
        level=logging.INFO,
        format="[%(levelname)s] %(asctime)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    _log = logging.getLogger("server_entrypoint")
    _log.info("🚀 server.py entrypoint — starting bot...")
    try:
        from bot import main as bot_main
        asyncio.run(bot_main())
    except KeyboardInterrupt:
        _log.info("🛑 Interrupted by user.")
    except Exception:
        # Show the full traceback so Render's log is not silent.
        _log.exception("❌ Bot failed to start (server.py entrypoint).")
        raise
