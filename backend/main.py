"""BoloFlow backend: mock enterprise APIs for the voice and manager agents.

Run from backend/:  uvicorn main:app --reload --port 8080
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")  # repo-root .env, if present (local only)

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402

from audit import AuditMiddleware  # noqa: E402
from routers import admin, approvals, field_sales, metrics, reports  # noqa: E402
from store import get_store  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_store()  # load seed data at startup; fail fast if it is missing
    yield


app = FastAPI(title="BoloFlow backend", version="0.1.0", lifespan=lifespan,
              description="Mock enterprise APIs (plan section 6). Workplace/HR endpoints: TODO post-MVP.")

# The rep web app (gateway) runs on another origin and polls /approvals/updates. No cookies are used.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.add_middleware(AuditMiddleware)  # added last = outermost, so it sees every POST

app.include_router(field_sales.router)
app.include_router(approvals.router)
app.include_router(metrics.router)
app.include_router(reports.router)
app.include_router(admin.router)
# TODO(post-MVP, Workplace pack): /hr/leave-balance, /hr/leave, /hr/timesheets, /hr/expenses.


@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok"}


@app.get("/manager", include_in_schema=False)
async def manager_page():
    return FileResponse(STATIC / "manager.html")


@app.get("/dashboard", include_in_schema=False)
async def dashboard_page():
    return FileResponse(STATIC / "dashboard.html")
