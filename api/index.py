import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode

_backend_dir = str(Path(__file__).resolve().parents[1] / "backend")
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

if os.getenv("VERCEL") and not os.getenv("DATABASE_URL"):
    os.environ["DATABASE_URL"] = "sqlite+pysqlite:////tmp/dellivery_ndr.db"

from app.db import init_db  # noqa: E402
from app.logging_filter import install_redacting_log_filter  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402

install_redacting_log_filter()
init_db()


class VercelPathMiddleware:
    def __init__(self, asgi_app):
        self.asgi_app = asgi_app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            qs = scope.get("query_string", b"").decode("latin-1")
            params = parse_qs(qs, keep_blank_values=True)
            if "__vpath" in params:
                vpath = unquote(params.pop("__vpath")[0])
                scope = dict(scope)
                scope["path"] = vpath
                scope["raw_path"] = vpath.encode("utf-8")
                scope["query_string"] = urlencode(params, doseq=True).encode("latin-1")
        await self.asgi_app(scope, receive, send)


app = VercelPathMiddleware(fastapi_app)
