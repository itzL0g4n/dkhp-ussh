"""FastAPI server for USSH Sniper Web (ready for Render.com)."""
from __future__ import annotations

import asyncio
import json
import os
import secrets
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import transfer
from web.engine import SessionState, make_config, manager

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
ASSETS_DIR = BASE_DIR.parent / "assets"

ACCESS_KEY = os.environ.get("ACCESS_KEY", "").strip()
ENABLE_DOCS = os.environ.get("ENABLE_DOCS", "").strip().lower() in ("1", "true", "yes")
_raw_origins = os.environ.get("ALLOWED_ORIGINS", "").strip()
ALLOWED_ORIGINS = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app = FastAPI(
    title="USSH Sniper Web",
    version="5.1.0",
    docs_url="/docs" if ENABLE_DOCS else None,
    redoc_url="/redoc" if ENABLE_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_DOCS else None,
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    # Explicitly block sourcemap requests
    if request.url.path.lower().endswith(".map"):
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Session-Id", "X-Access-Key"],
    )


def verify_access(
    x_access_key: str | None = Header(default=None),
    access_key: str | None = Query(default=None),
) -> None:
    if not ACCESS_KEY:
        return
    provided = (x_access_key or access_key or "").strip()
    if not secrets.compare_digest(provided, ACCESS_KEY):
        raise HTTPException(status_code=401, detail="Sai hoặc thiếu mã truy cập (ACCESS_KEY).")


def get_session(
    x_session_id: str | None = Header(default=None),
    session_id: str | None = Query(default=None),
) -> SessionState:
    sid = (x_session_id or session_id or "").strip()
    try:
        return manager.get(sid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


class PortalConfig(BaseModel):
    cookie: str = ""
    config_id: str = "1706"
    nam_hoc: str = "2025 - 2026"
    hoc_ky: str = "2"
    delay: float = Field(default=1.0, ge=0.0, le=300.0)


class TargetItem(BaseModel):
    ma_mon: str
    ma_lop_hp: str = ""
    ten_mon_full: str = ""


class StartRegisterRequest(PortalConfig):
    targets: list[TargetItem] = Field(default_factory=list)


class CatalogRequest(PortalConfig):
    subjects: list[str] = Field(default_factory=list)


class TransferSource(BaseModel):
    code: str
    subject: str
    name: str


class SingleTransferRequest(PortalConfig):
    source: TransferSource
    target: str


class WatchPair(BaseModel):
    source: str
    target: str
    subject: str
    name: str


class WatchRequest(PortalConfig):
    pairs: list[WatchPair] = Field(default_factory=list)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "auth_required": bool(ACCESS_KEY),
    }


@app.get("/api/state", dependencies=[Depends(verify_access)])
def get_state(state: SessionState = Depends(get_session)) -> dict[str, Any]:
    return state.snapshot()


@app.get("/api/events", dependencies=[Depends(verify_access)])
async def stream_events(
    request: Request,
    state: SessionState = Depends(get_session),
) -> StreamingResponse:
    async def event_generator():
        last_seq = -1
        while True:
            if await request.is_disconnected():
                break
            changed, snap = await asyncio.to_thread(state.wait_for_update, last_seq, 15.0)
            if changed:
                last_seq = snap["seq"]
                yield f"data: {json.dumps(snap, ensure_ascii=False)}\n\n"
            else:
                # Keep-alive comment for Render/Cloudflare proxies
                yield ": keepalive\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/catalog", dependencies=[Depends(verify_access)])
def lookup_catalog(payload: CatalogRequest, state: SessionState = Depends(get_session)) -> dict[str, Any]:
    config = make_config(payload.cookie, payload.config_id, payload.nam_hoc, payload.hoc_ky, payload.delay)
    if not all((config["COOKIE"], config["CONFIG_ID"], config["NAM_HOC"], config["HOC_KY"])):
        raise HTTPException(status_code=400, detail="Điền cookie và thông tin đợt đăng ký trước khi tra tên môn.")
    try:
        names = transfer.fetch_catalog(config)
    except Exception as exc:
        msg = transfer.error_message(exc)
        state.add_log(f"Tra tên môn · {msg}", "warn")
        status = 429 if isinstance(exc, transfer.Busy) else 400
        raise HTTPException(status_code=status, detail=msg) from exc

    with state.lock:
        state.catalog.update(names)
    requested = {s.strip().upper() for s in payload.subjects if s.strip()}
    filtered = {k: names[k] for k in requested if k in names} if requested else names
    state.add_log(f"Đã tải danh mục {len(names)} môn học.", "info")
    return {"names": filtered, "total": len(names)}


@app.post("/api/register/start", dependencies=[Depends(verify_access)])
def start_register(payload: StartRegisterRequest, state: SessionState = Depends(get_session)) -> dict[str, Any]:
    config = make_config(payload.cookie, payload.config_id, payload.nam_hoc, payload.hoc_ky, payload.delay)
    try:
        state.start_registration(config, [t.model_dump() for t in payload.targets])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "state": state.snapshot()}


@app.post("/api/transfer/load", dependencies=[Depends(verify_access)])
def load_transfer(payload: PortalConfig, state: SessionState = Depends(get_session)) -> dict[str, Any]:
    config = make_config(payload.cookie, payload.config_id, payload.nam_hoc, payload.hoc_ky, payload.delay)
    try:
        state.start_load_enrolled(config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "state": state.snapshot()}


@app.post("/api/transfer/submit", dependencies=[Depends(verify_access)])
def submit_transfer(payload: SingleTransferRequest, state: SessionState = Depends(get_session)) -> dict[str, Any]:
    config = make_config(payload.cookie, payload.config_id, payload.nam_hoc, payload.hoc_ky, payload.delay)
    try:
        state.start_single_transfer(config, payload.source.model_dump(), payload.target)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "state": state.snapshot()}


@app.post("/api/transfer/watch", dependencies=[Depends(verify_access)])
def watch_transfer(payload: WatchRequest, state: SessionState = Depends(get_session)) -> dict[str, Any]:
    config = make_config(payload.cookie, payload.config_id, payload.nam_hoc, payload.hoc_ky, payload.delay)
    try:
        state.start_watch_transfers(config, [p.model_dump() for p in payload.pairs])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "state": state.snapshot()}


@app.post("/api/stop", dependencies=[Depends(verify_access)])
def stop_job(state: SessionState = Depends(get_session)) -> dict[str, Any]:
    stopping = state.request_stop()
    return {"ok": True, "stopping": stopping, "state": state.snapshot()}


@app.post("/api/logs/clear", dependencies=[Depends(verify_access)])
def clear_logs(state: SessionState = Depends(get_session)) -> dict[str, Any]:
    state.clear_logs()
    return {"ok": True}


@app.get("/api/logo")
def serve_logo():
    logo_path = ASSETS_DIR / "logo_ussh.png"
    if not logo_path.exists():
        return JSONResponse(status_code=404, content={"detail": "Logo not found"})
    return FileResponse(logo_path, media_type="image/png")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")
