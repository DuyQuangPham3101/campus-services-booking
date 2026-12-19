"""FastAPI web server for mobile & desktop Shopee shipping label lookup and upload."""

from __future__ import annotations

import hashlib
import hmac
import io
import os
import secrets
import uuid
from pathlib import Path

from fastapi import Cookie, FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel

from indexer import LabelIndexer, SUPPORTED_EXTENSIONS
from storage import GitHubStorage

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", str(APP_DIR / "data")))
UPLOAD_DIR = DATA_DIR / "uploads"
STATIC_DIR = APP_DIR / "static"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

APP_PASSWORD = os.getenv("APP_PASSWORD", "").strip()
SESSION_SECRET = os.getenv("SESSION_SECRET", secrets.token_hex(16))

gh_storage = GitHubStorage()
indexer = LabelIndexer(DATA_DIR)

# On cloud startup, restore index from GitHub Private Repo if local cache is empty
if gh_storage.enabled and not indexer.records:
    if gh_storage.sync_index_down(indexer.cache_path):
        indexer._load_cache()


def _make_session_token() -> str:
    return hmac.new(SESSION_SECRET.encode(), APP_PASSWORD.encode(), hashlib.sha256).hexdigest()


def _require_auth(session_token: str | None) -> None:
    if not APP_PASSWORD:
        return
    if not session_token or not hmac.compare_digest(session_token, _make_session_token()):
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập")


def _ensure_local_image(image_path: str, image_name: str) -> Path:
    """Return local path to image, downloading from GitHub storage if missing locally."""
    p = Path(image_path)
    if p.exists():
        return p

    local_fallback = UPLOAD_DIR / image_name
    if local_fallback.exists():
        return local_fallback

    if gh_storage.enabled:
        raw = gh_storage.download_bytes(f"uploads/{image_name}")
        if raw:
            local_fallback.parent.mkdir(parents=True, exist_ok=True)
            local_fallback.write_bytes(raw)
            return local_fallback

    raise HTTPException(status_code=404, detail="Không tìm thấy file ảnh")


app = FastAPI(title="Tra cứu Phiếu In Đơn Shopee")
app.mount("/merger", StaticFiles(directory=str(STATIC_DIR / "merger"), html=True), name="merger")


class LoginRequest(BaseModel):
    password: str


@app.get("/", response_class=HTMLResponse)
def index_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/auth-status")
def auth_status(session_token: str | None = Cookie(default=None)) -> dict:
    if not APP_PASSWORD:
        return {"auth_required": False, "authenticated": True, "cloud_storage": gh_storage.enabled}
    ok = bool(session_token and hmac.compare_digest(session_token, _make_session_token()))
    return {"auth_required": True, "authenticated": ok, "cloud_storage": gh_storage.enabled}


@app.post("/api/login")
def login(body: LoginRequest, response: Response) -> dict:
    if not APP_PASSWORD or hmac.compare_digest(body.password.strip(), APP_PASSWORD):
        response.set_cookie(
            key="session_token",
            value=_make_session_token(),
            httponly=True,
            samesite="lax",
            max_age=60 * 60 * 24 * 30,
        )
        return {"ok": True}
    raise HTTPException(status_code=401, detail="Sai mật khẩu")


@app.post("/api/logout")
def logout(response: Response) -> dict:
    response.delete_cookie("session_token")
    return {"ok": True}


@app.get("/api/labels")
def search_labels(
    q: str = Query(default=""),
    session_token: str | None = Cookie(default=None),
) -> dict:
    _require_auth(session_token)
    matches = indexer.search(q)
    items = [
        {
            "record_id": r.record_id,
            "image_name": r.image_name,
            "label_index": r.label_index,
            "total_labels_in_image": r.total_labels_in_image,
            "tracking_id": r.tracking_id,
            "order_id": r.order_id,
            "buyer_name": r.buyer_name,
        }
        for r in matches[:150]
    ]
    return {"total": len(indexer.records), "matched": len(matches), "items": items}


@app.post("/api/upload")
async def upload_images(
    files: list[UploadFile] = File(...),
    session_token: str | None = Cookie(default=None),
) -> dict:
    _require_auth(session_token)
    added_labels = []
    processed_files = 0

    for up in files:
        orig_name = Path(up.filename or "label.jpg").name
        ext = Path(orig_name).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            continue

        raw = await up.read()
        if not raw:
            continue

        # Save with a unique prefix to prevent overwriting different batches with same filename
        safe_name = f"{uuid.uuid4().hex[:8]}_{orig_name}"
        dest = UPLOAD_DIR / safe_name
        dest.write_bytes(raw)

        created = indexer.process_image_file(dest, image_name=safe_name)
        processed_files += 1

        if gh_storage.enabled:
            gh_storage.upload_bytes(
                f"uploads/{safe_name}",
                raw,
                f"Upload shipping label {safe_name}",
            )

        for r in created:
            added_labels.append(
                {
                    "record_id": r.record_id,
                    "tracking_id": r.tracking_id,
                    "order_id": r.order_id,
                    "buyer_name": r.buyer_name,
                    "image_name": r.image_name,
                }
            )

    if gh_storage.enabled and processed_files > 0:
        gh_storage.sync_index_up(indexer.cache_path)

    return {
        "processed_files": processed_files,
        "added_count": len(added_labels),
        "total_labels": len(indexer.records),
        "added": added_labels,
    }


@app.get("/api/label-image")
def get_label_image(
    record_id: str = Query(...),
    full: int = Query(default=0),
    download: int = Query(default=0),
    session_token: str | None = Cookie(default=None),
) -> StreamingResponse:
    _require_auth(session_token)
    rec = next((r for r in indexer.records if r.record_id == record_id), None)
    if rec is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiếu")

    local_path = _ensure_local_image(rec.image_path, rec.image_name)
    img = Image.open(local_path).convert("RGB")
    if not full and rec.total_labels_in_image > 1:
        img = img.crop(tuple(rec.bbox))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    buf.seek(0)

    headers = {}
    if download:
        fname = f"{rec.tracking_id or 'phieu'}_{rec.order_id or rec.label_index}.jpg"
        headers["Content-Disposition"] = f'attachment; filename="{fname}"'

    return StreamingResponse(buf, media_type="image/jpeg", headers=headers)
