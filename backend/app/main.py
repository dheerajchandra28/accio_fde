from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.db import check_db_health, init_db
from app.logging_filter import install_redacting_log_filter
from app.routes.chat import router as chat_router
from app.routes.eval import router as eval_router
from app.routes.ops import router as ops_router
from app.routes.webhooks import router as webhooks_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    install_redacting_log_filter()
    init_db()
    yield


app = FastAPI(title="Dellivery NDR Rescue", version="0.1.0", lifespan=lifespan)
app.include_router(eval_router)
app.include_router(ops_router)
app.include_router(chat_router)
app.include_router(webhooks_router)


@app.get("/health")
def health():
    db_ok = check_db_health()
    return {"status": "ok" if db_ok else "degraded", "db": db_ok}


_frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _frontend_dist.exists() and (_frontend_dist / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=str(_frontend_dist / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return {"detail": "Not found"}
        return FileResponse(str(_frontend_dist / "index.html"))
