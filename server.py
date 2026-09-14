#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Za3bour Health Server - HTTP endpoint for Render/UptimeRobot.
Provides /health endpoint with database status when DB is available.
"""

from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import os
import json

# Shared health reference (set by bot.py after DB connect)
_health_refs = {"db_ok": False, "bot_ready": False}


def set_db_status(ok: bool):
    _health_refs["db_ok"] = bool(ok)


def set_bot_ready(ok: bool):
    _health_refs["bot_ready"] = bool(ok)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/health", "/healthz", "/"):
            payload = {
                "status": "ok",
                "bot_ready": _health_refs["bot_ready"],
                "db_ok": _health_refs["db_ok"],
                "env_db_url": bool(os.getenv("DATABASE_URL")),
            }
            self._send(200, json.dumps(payload).encode("utf-8"),
                       "application/json; charset=utf-8")
            return
        self._send(200, b'Bot is running!')

    def log_message(self, *args, **kwargs):
        # Silence default access logs
        return


def run_server():
    server = HTTPServer(('0.0.0.0', 10000), Handler)
    server.serve_forever()


# Start on import (daemon thread, same behavior as before)
threading.Thread(target=run_server, daemon=True).start()
