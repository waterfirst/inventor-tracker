"""ASGI wrapper for the server notebook's existing /app reverse proxy.

Nginx forwards the original ``/app/...`` path to port 8501.  The core FastAPI
application uses root-relative routes, so this wrapper removes only that known
deployment prefix before route matching.  Local root execution remains handled
by ``backend.main:app``.
"""
from __future__ import annotations

from .main import app as core_app


async def app(scope, receive, send):
    if scope["type"] in {"http", "websocket"}:
        path = scope.get("path", "")
        if path == "/app" or path.startswith("/app/"):
            scope = dict(scope)
            scope["root_path"] = f'{scope.get("root_path", "")}/app'
            scope["path"] = path[4:] or "/"
            scope["raw_path"] = scope["path"].encode("utf-8")
    await core_app(scope, receive, send)
