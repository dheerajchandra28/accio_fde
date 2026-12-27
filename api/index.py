import os
import sys
from pathlib import Path

# Add backend/ to sys.path so `from app...` imports resolve on Vercel
_backend_dir = str(Path(__file__).resolve().parents[1] / "backend")
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

# Default to writable /tmp SQLite on Vercel if no Postgres DATABASE_URL is configured
if os.getenv("VERCEL") and not os.getenv("DATABASE_URL"):
    os.environ["DATABASE_URL"] = "sqlite+pysqlite:////tmp/dellivery_ndr.db"

from app.main import app  # noqa: E402, F401
