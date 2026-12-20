"""Neural Nexus AI Institute — FastAPI Backend Application."""

from __future__ import annotations

import json
import re
import secrets
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from app.auth import (
    check_login_lockout,
    clear_failed_logins,
    create_session,
    delete_all_user_sessions,
    delete_session,
    get_current_admin,
    hash_password,
    log_admin_action,
    record_failed_login,
    require_admin_api,
    validate_password_strength,
    verify_csrf,
    verify_password,
)
from app.config import settings
from app.database import checkpoint_db, get_db, init_db, slugify
from app.exports import build_downloads_excel, build_enquiries_excel
from app.seed_assets import generate_cover_image

app = FastAPI(title="Neural Nexus AI Institute API", docs_url=None, redoc_url=None, openapi_url=None)

app.mount("/static", StaticFiles(directory=str(settings.STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(settings.TEMPLATES_DIR))


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.on_event("shutdown")
def on_shutdown() -> None:
    checkpoint_db()


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    return response


# ---------------------------------------------------------------------------
# Helpers & Validation
# ---------------------------------------------------------------------------

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOBILE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _clean_text(value: str, max_len: int = 500) -> str:
    return (value or "").strip()[:max_len]


def _normalize_mobile(value: str) -> str:
    return re.sub(r"[^0-9]", "", value or "")


def _safe_filename(filename: str) -> str:
    stem = Path(filename or "file").stem
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", stem).strip("_")[:60] or "file"
    return stem


def _validate_email(email: str) -> str:
    cleaned = email.strip().lower()
    if not EMAIL_RE.match(cleaned) or len(cleaned) > 160:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    return cleaned


def _validate_mobile(mobile: str) -> str:
    cleaned = mobile.strip()
    digits = _normalize_mobile(cleaned)
    if not MOBILE_RE.match(cleaned) or len(digits) < 7 or len(digits) > 15:
        raise HTTPException(status_code=400, detail="Please enter a valid mobile number.")
    return cleaned


def _get_public_settings() -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute("SELECT setting_key, setting_value FROM website_settings").fetchall()
    data = {r["setting_key"]: r["setting_value"] for r in rows}
    courses: list[dict[str, Any]] = []
    try:
        parsed = json.loads(data.get("courses_json", "[]"))
        if isinstance(parsed, list):
            courses = parsed
    except Exception:
        courses = []
    data["courses"] = courses
    data["announcement_enabled_bool"] = str(data.get("announcement_enabled", "true")).lower() in {"true", "1", "yes"}
    return data


def _generate_ref_id(prefix: str) -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    rand_part = secrets.token_hex(3).upper()
    return f"{prefix}-{date_part}-{rand_part}"


async def _save_uploaded_pdf(upload: UploadFile) -> tuple[str, str, int, bytes]:
    orig_name = Path(upload.filename or "manual.pdf").name
    ext = Path(orig_name).suffix.lower()
    if ext not in settings.ALLOWED_PDF_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only PDF files (.pdf) are allowed.")

    content = await upload.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
    if len(content) > settings.MAX_PDF_SIZE_BYTES:
        max_mb = settings.MAX_PDF_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(status_code=400, detail=f"PDF file exceeds the {max_mb} MB limit.")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Invalid PDF file header. Please upload a real PDF document.")

    stored_name = f"{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(4)}_{_safe_filename(orig_name)}.pdf"
    dest = (settings.MANUALS_STORAGE_DIR / stored_name).resolve()
    if dest.parent != settings.MANUALS_STORAGE_DIR.resolve():
        raise HTTPException(status_code=400, detail="Invalid destination path.")
    dest.write_bytes(content)
    return stored_name, orig_name[:180], len(content), content


async def _save_uploaded_cover(upload: UploadFile) -> tuple[str, bytes]:
    orig_name = Path(upload.filename or "cover.png").name
    ext = Path(orig_name).suffix.lower()
    if ext not in settings.ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Cover image must be PNG, JPG, JPEG, or WebP.")

    content = await upload.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded cover image is empty.")
    if len(content) > settings.MAX_IMAGE_SIZE_BYTES:
        max_mb = settings.MAX_IMAGE_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(status_code=400, detail=f"Cover image exceeds the {max_mb} MB limit.")

    stored_name = f"cover_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(4)}{ext}"
    dest = (settings.COVERS_STORAGE_DIR / stored_name).resolve()
    if dest.parent != settings.COVERS_STORAGE_DIR.resolve():
        raise HTTPException(status_code=400, detail="Invalid destination path.")
    dest.write_bytes(content)
    return stored_name, content


def _serialize_manual_public(row: sqlite3.Row) -> dict[str, Any]:
    cover = row["cover_image_filename"]
    return {
        "id": row["id"],
        "manual_code": row["manual_code"],
        "title": row["title"],
        "short_description": row["short_description"],
        "detailed_description": row["detailed_description"],
        "category_id": row["category_id"],
        "category_name": row["category_name_snapshot"],
        "page_count": row["page_count"],
        "difficulty_level": row["difficulty_level"],
        "author": row["author"],
        "cover_url": f"/covers/{cover}" if cover else "",
        "pdf_size_kb": round((row["pdf_size_bytes"] or 0) / 1024, 1),
        "publication_date": row["publication_date"] or "",
        "tags": row["tags"] or "",
        "status": row["status"],
        "download_count": row["download_count"],
        "updated_at": row["updated_at"],
        "created_at": row["created_at"],
    }


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------

class EnquiryCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    mobile_number: str = Field(..., min_length=7, max_length=20)
    email: str = Field(..., min_length=5, max_length=160)
    course_interested: str = Field(..., min_length=2, max_length=150)
    city_location: str = Field(..., min_length=2, max_length=120)
    qualification: str = Field(..., min_length=2, max_length=120)
    submission_key: Optional[str] = Field(default=None, max_length=80)


class DownloadRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    mobile_number: str = Field(..., min_length=7, max_length=20)
    email: str = Field(..., min_length=5, max_length=160)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=80)
    password: str = Field(..., min_length=1, max_length=200)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=8, max_length=200)
    confirm_password: str = Field(..., min_length=8, max_length=200)


class DescriptionUpdate(BaseModel):
    short_description: str = Field(..., min_length=5, max_length=1000)
    detailed_description: Optional[str] = Field(default="", max_length=8000)


class StatusUpdate(BaseModel):
    status: str = Field(..., min_length=2, max_length=40)


class EnquiryStatusUpdate(BaseModel):
    status: str = Field(..., min_length=2, max_length=40)
    notes: Optional[str] = Field(default="", max_length=2000)


class CategoryPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    description: Optional[str] = Field(default="", max_length=400)
    display_order: Optional[int] = Field(default=0, ge=0, le=999)
    is_active: Optional[bool] = True


class SettingsUpdate(BaseModel):
    settings: dict[str, str]


# ---------------------------------------------------------------------------
# Public Pages & Cover Images (PDFs are NEVER served statically)
# ---------------------------------------------------------------------------

@app.get("/covers/{filename}")
def serve_cover_image(filename: str):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename.")
    path = (settings.COVERS_STORAGE_DIR / filename).resolve()
    if path.parent != settings.COVERS_STORAGE_DIR.resolve():
        raise HTTPException(status_code=400, detail="Invalid filename.")
    if not path.exists():
        with get_db() as conn:
            row = conn.execute(
                "SELECT cover_image_data FROM manuals WHERE cover_image_filename = ? AND cover_image_data IS NOT NULL LIMIT 1",
                (filename,),
            ).fetchone()
        if not row or not row["cover_image_data"]:
            raise HTTPException(status_code=404, detail="Cover image not found.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(row["cover_image_data"])
    return FileResponse(str(path))


@app.get("/", response_class=HTMLResponse)
def home_page(request: Request):
    site = _get_public_settings()
    with get_db() as conn:
        categories = conn.execute(
            "SELECT id, name, slug, description FROM manual_categories WHERE is_active = 1 ORDER BY display_order, name"
        ).fetchall()
        featured_rows = conn.execute(
            """
            SELECT * FROM manuals
            WHERE status = 'Published'
            ORDER BY COALESCE(publication_date, created_at) DESC, id DESC
            LIMIT 6
            """
        ).fetchall()
        total_manuals = conn.execute(
            "SELECT COUNT(*) FROM manuals WHERE status = 'Published'"
        ).fetchone()[0]

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "request": request,
            "site": site,
            "categories": [dict(c) for c in categories],
            "featured_manuals": [_serialize_manual_public(r) for r in featured_rows],
            "total_manuals": total_manuals,
            "total_categories": len(categories),
            "active_page": "home",
        },
    )


@app.get("/manuals", response_class=HTMLResponse)
def manuals_page(request: Request):
    site = _get_public_settings()
    with get_db() as conn:
        categories = conn.execute(
            """
            SELECT c.id, c.name, c.slug, COUNT(m.id) AS manual_count
            FROM manual_categories c
            LEFT JOIN manuals m ON m.category_id = c.id AND m.status = 'Published'
            WHERE c.is_active = 1
            GROUP BY c.id
            ORDER BY c.display_order, c.name
            """
        ).fetchall()
        total_manuals = conn.execute(
            "SELECT COUNT(*) FROM manuals WHERE status = 'Published'"
        ).fetchone()[0]

    return templates.TemplateResponse(
        request,
        "manuals.html",
        {
            "request": request,
            "site": site,
            "categories": [dict(c) for c in categories],
            "total_manuals": total_manuals,
            "active_page": "manuals",
        },
    )


@app.get("/manuals/{manual_id}")
def manual_share_link_redirect(manual_id: int):
    """Direct shareable link for any manual: opens its detail & gated download modal."""
    return RedirectResponse(url=f"/manuals?manual={manual_id}", status_code=302)


# ---------------------------------------------------------------------------
# Public APIs
# ---------------------------------------------------------------------------

@app.get("/api/public/health")
def health_check():
    return {"status": "ok", "service": settings.APP_NAME}


@app.get("/api/public/settings")
def api_public_settings():
    return _get_public_settings()


@app.get("/api/public/categories")
def api_public_categories():
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.name, c.slug, c.description, c.display_order,
                   COUNT(m.id) AS manual_count
            FROM manual_categories c
            LEFT JOIN manuals m ON m.category_id = c.id AND m.status = 'Published'
            WHERE c.is_active = 1
            GROUP BY c.id
            ORDER BY c.display_order, c.name
            """
        ).fetchall()
    return {"categories": [dict(r) for r in rows]}


@app.get("/api/public/manuals")
def api_public_manuals(
    search: str = Query(default="", max_length=120),
    category_id: Optional[int] = Query(default=None),
    level: str = Query(default="", max_length=30),
    sort: str = Query(default="latest", max_length=20),
):
    where = ["status = 'Published'"]
    params: list[Any] = []

    if search.strip():
        like = f"%{search.strip()}%"
        where.append("(title LIKE ? OR short_description LIKE ? OR tags LIKE ? OR category_name_snapshot LIKE ?)")
        params.extend([like, like, like, like])
    if category_id is not None:
        where.append("category_id = ?")
        params.append(category_id)
    if level.strip() in {"Beginner", "Intermediate", "Advanced"}:
        where.append("difficulty_level = ?")
        params.append(level.strip())

    order_map = {
        "latest": "COALESCE(publication_date, created_at) DESC, updated_at DESC, id DESC",
        "title": "title ASC",
        "popular": "download_count DESC, id DESC",
        "pages": "page_count DESC, id DESC",
    }
    order_by = order_map.get(sort, order_map["latest"])

    sql = f"SELECT * FROM manuals WHERE {' AND '.join(where)} ORDER BY {order_by}"
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
        total_all = conn.execute("SELECT COUNT(*) FROM manuals WHERE status = 'Published'").fetchone()[0]

    return {
        "count": len(rows),
        "total_available": total_all,
        "manuals": [_serialize_manual_public(r) for r in rows],
    }


@app.get("/api/public/manuals/{manual_id}")
def api_public_manual_detail(manual_id: int):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM manuals WHERE id = ? AND status = 'Published'", (manual_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Manual not found.")
    return _serialize_manual_public(row)


@app.post("/api/public/enquiries", status_code=201)
def api_submit_enquiry(payload: EnquiryCreate):
    full_name = _clean_text(payload.full_name, 120)
    mobile = _validate_mobile(payload.mobile_number)
    email = _validate_email(payload.email)
    course = _clean_text(payload.course_interested, 150)
    city = _clean_text(payload.city_location, 120)
    qualification = _clean_text(payload.qualification, 120)
    sub_key = _clean_text(payload.submission_key or "", 80) or None

    mobile_norm = _normalize_mobile(mobile)
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=settings.ENQUIRY_DUPLICATE_WINDOW_MINUTES)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    with get_db() as conn:
        if sub_key:
            dup_key = conn.execute(
                "SELECT enquiry_id FROM student_enquiries WHERE submission_key = ?", (sub_key,)
            ).fetchone()
            if dup_key:
                raise HTTPException(
                    status_code=409,
                    detail=f"This enquiry was already submitted (Enquiry ID: {dup_key['enquiry_id']}).",
                )

        # Prevent accidental duplicate submission for same email/mobile + course within cooldown window
        recent = conn.execute(
            """
            SELECT enquiry_id, mobile_number FROM student_enquiries
            WHERE course_interested = ? AND created_at >= ?
              AND (LOWER(email) = ? OR REPLACE(REPLACE(REPLACE(mobile_number, ' ', ''), '-', ''), '+', '') = ?)
            LIMIT 1
            """,
            (course, cutoff, email, mobile_norm),
        ).fetchone()
        if recent:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"A similar enquiry for '{course}' was already received recently "
                    f"(Enquiry ID: {recent['enquiry_id']}). Our team will contact you shortly."
                ),
            )

        enquiry_id = _generate_ref_id("ENQ")
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            INSERT INTO student_enquiries (
                enquiry_id, full_name, mobile_number, email, course_interested,
                city_location, qualification, status, submission_key, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'New', ?, ?, ?)
            """,
            (enquiry_id, full_name, mobile, email, course, city, qualification, sub_key, now_str, now_str),
        )

    return {
        "success": True,
        "enquiry_id": enquiry_id,
        "submitted_at": now_str,
        "message": f"Thank you, {full_name}! Your enquiry has been submitted successfully. Reference ID: {enquiry_id}",
    }


@app.post("/api/public/manuals/{manual_id}/request-download")
def api_request_manual_download(manual_id: int, payload: DownloadRequest, request: Request):
    visitor_name = _clean_text(payload.full_name, 120)
    mobile = _validate_mobile(payload.mobile_number)
    email = _validate_email(payload.email)
    ip = _client_ip(request)

    with get_db() as conn:
        manual = conn.execute(
            "SELECT * FROM manuals WHERE id = ? AND status = 'Published'", (manual_id,)
        ).fetchone()
        if not manual:
            raise HTTPException(status_code=404, detail="Manual not found or unavailable.")

        pdf_path = (settings.MANUALS_STORAGE_DIR / manual["pdf_filename"]).resolve()
        if not pdf_path.exists():
            if manual["pdf_data"]:
                pdf_path.parent.mkdir(parents=True, exist_ok=True)
                pdf_path.write_bytes(manual["pdf_data"])
            else:
                raise HTTPException(status_code=404, detail="PDF file is currently unavailable. Please contact support.")

        record_id = _generate_ref_id("DWN")
        now = datetime.now(timezone.utc)
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")
        token = secrets.token_urlsafe(32)
        expires_str = (now + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            """
            INSERT INTO manual_downloads (
                download_record_id, manual_id, manual_title_snapshot, category_name_snapshot,
                visitor_name, mobile_number, email, ip_address, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record_id,
                manual["id"],
                manual["title"],
                manual["category_name_snapshot"],
                visitor_name,
                mobile,
                email,
                ip,
                now_str,
            ),
        )
        conn.execute(
            "UPDATE manuals SET download_count = download_count + 1 WHERE id = ?", (manual["id"],)
        )
        conn.execute(
            """
            INSERT INTO download_tokens (token, manual_id, download_record_id, used, expires_at, created_at)
            VALUES (?, ?, ?, 0, ?, ?)
            """,
            (token, manual["id"], record_id, expires_str, now_str),
        )

    return {
        "success": True,
        "download_record_id": record_id,
        "download_url": f"/api/public/downloads/{token}",
        "manual_title": manual["title"],
        "message": f"Registration complete! Your download for '{manual['title']}' is ready. Record ID: {record_id}",
    }


@app.get("/api/public/downloads/{token}")
def api_execute_manual_download(token: str):
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        tok = conn.execute(
            """
            SELECT t.token, t.used, t.expires_at, t.manual_id,
                   m.pdf_filename, m.pdf_original_name, m.pdf_data, m.title
            FROM download_tokens t
            JOIN manuals m ON m.id = t.manual_id
            WHERE t.token = ?
            """,
            (token,),
        ).fetchone()
        if not tok:
            raise HTTPException(
                status_code=403,
                detail="Invalid download link. Please complete the registration form to download this manual.",
            )
        if tok["used"]:
            raise HTTPException(
                status_code=403,
                detail="This download link has already been used. Please submit the form again to re-download.",
            )
        if tok["expires_at"] <= now_str:
            raise HTTPException(
                status_code=403,
                detail="This download link has expired. Please submit the registration form again.",
            )

        pdf_path = (settings.MANUALS_STORAGE_DIR / tok["pdf_filename"]).resolve()
        if pdf_path.parent != settings.MANUALS_STORAGE_DIR.resolve():
            raise HTTPException(status_code=400, detail="Invalid file path.")
        if not pdf_path.exists():
            if tok["pdf_data"]:
                pdf_path.parent.mkdir(parents=True, exist_ok=True)
                pdf_path.write_bytes(tok["pdf_data"])
            else:
                raise HTTPException(status_code=404, detail="Manual PDF file not found on server.")

        conn.execute("UPDATE download_tokens SET used = 1 WHERE token = ?", (token,))

    download_name = tok["pdf_original_name"] or f"{slugify(tok['title'])}.pdf"
    return FileResponse(
        str(pdf_path),
        media_type="application/pdf",
        filename=download_name,
        headers={"Cache-Control": "no-store"},
    )


# ---------------------------------------------------------------------------
# Admin HTML Pages
# ---------------------------------------------------------------------------

@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request):
    admin = get_current_admin(request)
    if admin:
        if admin["must_change_password"]:
            return RedirectResponse(url="/admin/change-password", status_code=302)
        return RedirectResponse(url="/admin", status_code=302)
    return templates.TemplateResponse(request, "admin_login.html", {"request": request, "site": _get_public_settings()})


@app.get("/admin/change-password", response_class=HTMLResponse)
def admin_change_password_page(request: Request):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)
    return templates.TemplateResponse(
        request,
        "admin_change_password.html",
        {
            "request": request,
            "site": _get_public_settings(),
            "admin": admin,
        },
    )


@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard_page(request: Request):
    admin = get_current_admin(request)
    if not admin:
        return RedirectResponse(url="/admin/login", status_code=302)
    if admin["must_change_password"]:
        return RedirectResponse(url="/admin/change-password", status_code=302)
    return templates.TemplateResponse(
        request,
        "admin_dashboard.html",
        {
            "request": request,
            "site": _get_public_settings(),
            "admin": admin,
        },
    )


# ---------------------------------------------------------------------------
# Admin Authentication APIs
# ---------------------------------------------------------------------------

@app.post("/api/admin/login")
def api_admin_login(payload: LoginRequest, request: Request):
    username = payload.username.strip()
    ip = _client_ip(request)
    ua = request.headers.get("user-agent", "")

    with get_db() as conn:
        user = conn.execute(
            "SELECT * FROM admin_users WHERE username = ?", (username,)
        ).fetchone()

    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    lock_remaining = check_login_lockout(user["locked_until"])
    if lock_remaining:
        mins = max(1, (lock_remaining + 59) // 60)
        raise HTTPException(
            status_code=429,
            detail=f"Account temporarily locked due to too many failed attempts. Try again in {mins} minute(s).",
        )

    if not verify_password(payload.password, user["password_hash"]):
        locked_until = record_failed_login(user["id"], user["failed_attempts"])
        if locked_until:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed attempts. Account locked for {settings.LOCKOUT_MINUTES} minutes.",
            )
        remaining_tries = max(0, settings.MAX_LOGIN_ATTEMPTS - (user["failed_attempts"] + 1))
        raise HTTPException(
            status_code=401,
            detail=f"Invalid username or password. {remaining_tries} attempt(s) remaining before lockout.",
        )

    clear_failed_logins(user["id"])
    session_id, csrf_token = create_session(user["id"], ip, ua)
    must_change = bool(user["must_change_password"])

    log_admin_action(
        {"user_id": user["id"], "username": user["username"]},
        "ADMIN_LOGIN",
        "admin_users",
        str(user["id"]),
        "Successful admin login",
        ip,
    )

    resp = JSONResponse(
        {
            "success": True,
            "username": user["username"],
            "must_change_password": must_change,
            "csrf_token": csrf_token,
            "redirect_url": "/admin/change-password" if must_change else "/admin",
        }
    )
    resp.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=session_id,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite="lax",
        max_age=settings.SESSION_TIMEOUT_MINUTES * 60,
        path="/",
    )
    return resp


@app.post("/api/admin/logout")
def api_admin_logout(request: Request):
    admin = get_current_admin(request)
    if admin:
        verify_csrf(request, admin)
        log_admin_action(admin, "ADMIN_LOGOUT", "admin_users", str(admin["user_id"]), "Admin logged out", _client_ip(request))
        delete_session(admin["session_id"])
    resp = JSONResponse({"success": True, "redirect_url": "/admin/login"})
    resp.delete_cookie(settings.SESSION_COOKIE_NAME, path="/")
    return resp


@app.get("/api/admin/me")
def api_admin_me(admin: dict[str, Any] = Depends(lambda r: require_admin_api(r, allow_password_change_pending=True))):
    return {
        "username": admin["username"],
        "full_name": admin["full_name"],
        "must_change_password": admin["must_change_password"],
        "last_login_at": admin["last_login_at"],
    }


@app.post("/api/admin/change-password")
def api_admin_change_password(payload: ChangePasswordRequest, request: Request):
    admin = require_admin_api(request, allow_password_change_pending=True)
    verify_csrf(request, admin)

    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="New password and confirmation do not match.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="New password must be different from your current password.")

    pw_err = validate_password_strength(payload.new_password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    with get_db() as conn:
        user = conn.execute("SELECT id, password_hash FROM admin_users WHERE id = ?", (admin["user_id"],)).fetchone()
        if not user or not verify_password(payload.current_password, user["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            UPDATE admin_users
            SET password_hash = ?, must_change_password = 0, updated_at = ?
            WHERE id = ?
            """,
            (hash_password(payload.new_password), now_str, admin["user_id"]),
        )

    delete_all_user_sessions(admin["user_id"], except_session_id=admin["session_id"])
    log_admin_action(admin, "PASSWORD_CHANGED", "admin_users", str(admin["user_id"]), "Admin password updated", _client_ip(request))
    return {"success": True, "message": "Password changed successfully.", "redirect_url": "/admin"}


# ---------------------------------------------------------------------------
# Admin Dashboard & Analytics APIs
# ---------------------------------------------------------------------------

@app.get("/api/admin/dashboard")
def api_admin_dashboard(admin: dict[str, Any] = Depends(require_admin_api)):
    with get_db() as conn:
        total_manuals = conn.execute("SELECT COUNT(*) FROM manuals").fetchone()[0]
        published_manuals = conn.execute("SELECT COUNT(*) FROM manuals WHERE status = 'Published'").fetchone()[0]
        total_enquiries = conn.execute("SELECT COUNT(*) FROM student_enquiries").fetchone()[0]
        total_downloads = conn.execute("SELECT COUNT(*) FROM manual_downloads").fetchone()[0]
        total_categories = conn.execute("SELECT COUNT(*) FROM manual_categories WHERE is_active = 1").fetchone()[0]

        # Unique registered visitors across enquiries + manual downloads (by lowercase email)
        total_visitors = conn.execute(
            """
            SELECT COUNT(DISTINCT email_norm) FROM (
                SELECT LOWER(email) AS email_norm FROM student_enquiries
                UNION
                SELECT LOWER(email) AS email_norm FROM manual_downloads
            )
            """
        ).fetchone()[0]

        recent_downloads = conn.execute(
            """
            SELECT download_record_id, manual_title_snapshot, category_name_snapshot,
                   visitor_name, mobile_number, email, created_at
            FROM manual_downloads
            ORDER BY id DESC
            LIMIT 8
            """
        ).fetchall()

        top_manuals = conn.execute(
            """
            SELECT manual_title_snapshot AS title, COUNT(*) AS downloads
            FROM manual_downloads
            GROUP BY manual_title_snapshot
            ORDER BY downloads DESC
            LIMIT 8
            """
        ).fetchall()

        category_interest = conn.execute(
            """
            SELECT category_name_snapshot AS category, COUNT(*) AS downloads
            FROM manual_downloads
            GROUP BY category_name_snapshot
            ORDER BY downloads DESC
            LIMIT 8
            """
        ).fetchall()

        daily_downloads = conn.execute(
            """
            SELECT SUBSTR(created_at, 1, 10) AS day, COUNT(*) AS downloads
            FROM manual_downloads
            GROUP BY day
            ORDER BY day DESC
            LIMIT 14
            """
        ).fetchall()

        monthly_downloads = conn.execute(
            """
            SELECT SUBSTR(created_at, 1, 7) AS month, COUNT(*) AS downloads
            FROM manual_downloads
            GROUP BY month
            ORDER BY month DESC
            LIMIT 12
            """
        ).fetchall()

        enquiries_by_course = conn.execute(
            """
            SELECT course_interested AS course, COUNT(*) AS count
            FROM student_enquiries
            GROUP BY course_interested
            ORDER BY count DESC
            LIMIT 8
            """
        ).fetchall()

        recent_logs = conn.execute(
            """
            SELECT admin_username, action, entity_type, details, created_at
            FROM admin_activity_logs
            ORDER BY id DESC
            LIMIT 12
            """
        ).fetchall()

    return {
        "kpis": {
            "total_manuals": total_manuals,
            "published_manuals": published_manuals,
            "total_enquiries": total_enquiries,
            "total_downloads": total_downloads,
            "total_visitors": total_visitors,
            "total_categories": total_categories,
            "recent_downloads_count": len(recent_downloads),
        },
        "recent_downloads": [dict(r) for r in recent_downloads],
        "top_manuals": [dict(r) for r in top_manuals],
        "category_interest": [dict(r) for r in category_interest],
        "daily_downloads": list(reversed([dict(r) for r in daily_downloads])),
        "monthly_downloads": list(reversed([dict(r) for r in monthly_downloads])),
        "enquiries_by_course": [dict(r) for r in enquiries_by_course],
        "recent_logs": [dict(r) for r in recent_logs],
    }


# ---------------------------------------------------------------------------
# Admin Manual Management & Description Management (Sections A & B)
# ---------------------------------------------------------------------------

@app.get("/api/admin/manuals")
def api_admin_list_manuals(
    search: str = Query(default="", max_length=120),
    category_id: Optional[int] = Query(default=None),
    status_filter: str = Query(default="", max_length=20),
    admin: dict[str, Any] = Depends(require_admin_api),
):
    where = ["1=1"]
    params: list[Any] = []
    if search.strip():
        like = f"%{search.strip()}%"
        where.append("(title LIKE ? OR short_description LIKE ? OR tags LIKE ? OR manual_code LIKE ?)")
        params.extend([like, like, like, like])
    if category_id is not None:
        where.append("category_id = ?")
        params.append(category_id)
    if status_filter in {"Published", "Draft"}:
        where.append("status = ?")
        params.append(status_filter)

    sql = f"SELECT * FROM manuals WHERE {' AND '.join(where)} ORDER BY id DESC"
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return {"manuals": [_serialize_manual_public(r) for r in rows]}


@app.get("/api/admin/manuals/{manual_id}/pdf")
def api_admin_preview_pdf(manual_id: int, admin: dict[str, Any] = Depends(require_admin_api)):
    with get_db() as conn:
        row = conn.execute("SELECT pdf_filename, pdf_original_name, pdf_data FROM manuals WHERE id = ?", (manual_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Manual not found.")
    path = (settings.MANUALS_STORAGE_DIR / row["pdf_filename"]).resolve()
    if not path.exists():
        if row["pdf_data"]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(row["pdf_data"])
        else:
            raise HTTPException(status_code=404, detail="PDF file missing.")
    return FileResponse(str(path), media_type="application/pdf", filename=row["pdf_original_name"])


@app.post("/api/admin/manuals", status_code=201)
async def api_admin_create_manual(
    request: Request,
    title: str = Form(...),
    short_description: str = Form(...),
    detailed_description: str = Form(""),
    category_id: int = Form(...),
    page_count: int = Form(0),
    difficulty_level: str = Form("Intermediate"),
    author: str = Form("Neural Nexus AI Institute"),
    publication_date: str = Form(""),
    tags: str = Form(""),
    status_val: str = Form("Published"),
    pdf_file: UploadFile = File(...),
    cover_image: Optional[UploadFile] = File(None),
):
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    title_c = _clean_text(title, 200)
    short_c = _clean_text(short_description, 1000)
    detail_c = _clean_text(detailed_description, 8000)
    if not title_c or not short_c:
        raise HTTPException(status_code=400, detail="Manual title and short description are required.")
    if difficulty_level not in {"Beginner", "Intermediate", "Advanced"}:
        raise HTTPException(status_code=400, detail="Invalid difficulty level.")
    if status_val not in {"Published", "Draft"}:
        status_val = "Published"

    with get_db() as conn:
        cat = conn.execute("SELECT id, name FROM manual_categories WHERE id = ?", (category_id,)).fetchone()
        if not cat:
            raise HTTPException(status_code=400, detail="Selected category does not exist.")

    pdf_filename, pdf_orig, pdf_size, pdf_bytes = await _save_uploaded_pdf(pdf_file)

    manual_code = _generate_ref_id("MAN")
    cover_filename: Optional[str] = None
    cover_bytes: Optional[bytes] = None
    if cover_image and cover_image.filename:
        cover_filename, cover_bytes = await _save_uploaded_cover(cover_image)
    else:
        # Auto-generate a crisp branded cover PNG if none uploaded
        cover_filename = f"{manual_code.lower()}_cover.png"
        accent = {"Beginner": "#06B6D4", "Intermediate": "#2563EB", "Advanced": "#7C3AED"}.get(
            difficulty_level, "#2563EB"
        )
        cover_dest = settings.COVERS_STORAGE_DIR / cover_filename
        generate_cover_image(
            cover_dest,
            title_c,
            cat["name"],
            difficulty_level,
            accent,
        )
        cover_bytes = cover_dest.read_bytes() if cover_dest.exists() else None

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    pub_date = publication_date.strip() or now_str[:10]

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO manuals (
                manual_code, title, short_description, detailed_description,
                category_id, category_name_snapshot, page_count, difficulty_level,
                author, cover_image_filename, cover_image_data, pdf_filename, pdf_original_name,
                pdf_size_bytes, pdf_data, publication_date, tags, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                manual_code,
                title_c,
                short_c,
                detail_c,
                cat["id"],
                cat["name"],
                max(0, int(page_count)),
                difficulty_level,
                _clean_text(author, 120) or "Neural Nexus AI Institute",
                cover_filename,
                cover_bytes,
                pdf_filename,
                pdf_orig,
                pdf_size,
                pdf_bytes,
                pub_date,
                _clean_text(tags, 300),
                status_val,
                now_str,
                now_str,
            ),
        )
        new_id = cur.lastrowid
        row = conn.execute("SELECT * FROM manuals WHERE id = ?", (new_id,)).fetchone()

    log_admin_action(admin, "MANUAL_CREATED", "manuals", str(new_id), f"Created manual: {title_c}", _client_ip(request))
    return {"success": True, "manual": _serialize_manual_public(row), "message": "Manual uploaded and saved successfully."}


@app.put("/api/admin/manuals/{manual_id}")
async def api_admin_update_manual(
    manual_id: int,
    request: Request,
    title: str = Form(...),
    short_description: str = Form(...),
    detailed_description: str = Form(""),
    category_id: int = Form(...),
    page_count: int = Form(0),
    difficulty_level: str = Form("Intermediate"),
    author: str = Form("Neural Nexus AI Institute"),
    publication_date: str = Form(""),
    tags: str = Form(""),
    status_val: str = Form("Published"),
    pdf_file: Optional[UploadFile] = File(None),
    cover_image: Optional[UploadFile] = File(None),
):
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    with get_db() as conn:
        existing = conn.execute("SELECT * FROM manuals WHERE id = ?", (manual_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Manual not found.")
        cat = conn.execute("SELECT id, name FROM manual_categories WHERE id = ?", (category_id,)).fetchone()
        if not cat:
            raise HTTPException(status_code=400, detail="Selected category does not exist.")

    title_c = _clean_text(title, 200)
    short_c = _clean_text(short_description, 1000)
    detail_c = _clean_text(detailed_description, 8000)
    if not title_c or not short_c:
        raise HTTPException(status_code=400, detail="Title and short description are required.")
    if difficulty_level not in {"Beginner", "Intermediate", "Advanced"}:
        raise HTTPException(status_code=400, detail="Invalid difficulty level.")
    if status_val not in {"Published", "Draft"}:
        status_val = existing["status"]

    pdf_filename = existing["pdf_filename"]
    pdf_orig = existing["pdf_original_name"]
    pdf_size = existing["pdf_size_bytes"]
    pdf_bytes = existing["pdf_data"]
    replaced_pdf = False
    if pdf_file and pdf_file.filename:
        pdf_filename, pdf_orig, pdf_size, pdf_bytes = await _save_uploaded_pdf(pdf_file)
        replaced_pdf = True

    cover_filename = existing["cover_image_filename"]
    cover_bytes = existing["cover_image_data"]
    if cover_image and cover_image.filename:
        cover_filename, cover_bytes = await _save_uploaded_cover(cover_image)

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            """
            UPDATE manuals
            SET title = ?, short_description = ?, detailed_description = ?,
                category_id = ?, category_name_snapshot = ?, page_count = ?,
                difficulty_level = ?, author = ?, cover_image_filename = ?, cover_image_data = ?,
                pdf_filename = ?, pdf_original_name = ?, pdf_size_bytes = ?, pdf_data = ?,
                publication_date = ?, tags = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                title_c,
                short_c,
                detail_c,
                cat["id"],
                cat["name"],
                max(0, int(page_count)),
                difficulty_level,
                _clean_text(author, 120) or "Neural Nexus AI Institute",
                cover_filename,
                cover_bytes,
                pdf_filename,
                pdf_orig,
                pdf_size,
                pdf_bytes,
                publication_date.strip() or existing["publication_date"],
                _clean_text(tags, 300),
                status_val,
                now_str,
                manual_id,
            ),
        )
        updated = conn.execute("SELECT * FROM manuals WHERE id = ?", (manual_id,)).fetchone()

    detail_msg = f"Updated manual: {title_c}" + (" (PDF replaced)" if replaced_pdf else "")
    log_admin_action(admin, "MANUAL_UPDATED", "manuals", str(manual_id), detail_msg, _client_ip(request))
    return {"success": True, "manual": _serialize_manual_public(updated), "message": "Manual updated successfully."}


@app.patch("/api/admin/manuals/{manual_id}/description")
def api_admin_update_description(manual_id: int, payload: DescriptionUpdate, request: Request):
    """Mandatory Description Management: update description without re-uploading PDF."""
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    short_c = _clean_text(payload.short_description, 1000)
    detail_c = _clean_text(payload.detailed_description or "", 8000)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        existing = conn.execute("SELECT id, title FROM manuals WHERE id = ?", (manual_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Manual not found.")
        conn.execute(
            """
            UPDATE manuals
            SET short_description = ?, detailed_description = ?, updated_at = ?
            WHERE id = ?
            """,
            (short_c, detail_c, now_str, manual_id),
        )
        updated = conn.execute("SELECT * FROM manuals WHERE id = ?", (manual_id,)).fetchone()

    log_admin_action(
        admin,
        "DESCRIPTION_UPDATED",
        "manuals",
        str(manual_id),
        f"Updated description for: {existing['title']} (PDF preserved)",
        _client_ip(request),
    )
    return {
        "success": True,
        "manual": _serialize_manual_public(updated),
        "message": "Description updated immediately. Existing PDF and historical downloads preserved.",
    }


@app.patch("/api/admin/manuals/{manual_id}/status")
def api_admin_update_manual_status(manual_id: int, payload: StatusUpdate, request: Request):
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    if payload.status not in {"Published", "Draft"}:
        raise HTTPException(status_code=400, detail="Status must be Published or Draft.")
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        existing = conn.execute("SELECT id, title FROM manuals WHERE id = ?", (manual_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Manual not found.")
        conn.execute("UPDATE manuals SET status = ?, updated_at = ? WHERE id = ?", (payload.status, now_str, manual_id))

    log_admin_action(
        admin,
        "MANUAL_STATUS_CHANGED",
        "manuals",
        str(manual_id),
        f"Set '{existing['title']}' to {payload.status}",
        _client_ip(request),
    )
    return {"success": True, "status": payload.status, "message": f"Manual status set to {payload.status}."}


@app.delete("/api/admin/manuals/{manual_id}")
def api_admin_delete_manual(manual_id: int, request: Request):
    """Delete manual while preserving historical student enquiry & download records (via snapshots + ON DELETE SET NULL)."""
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    with get_db() as conn:
        existing = conn.execute("SELECT id, title FROM manuals WHERE id = ?", (manual_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Manual not found.")
        conn.execute("DELETE FROM manuals WHERE id = ?", (manual_id,))

    log_admin_action(
        admin,
        "MANUAL_DELETED",
        "manuals",
        str(manual_id),
        f"Deleted manual: {existing['title']} (historical records preserved)",
        _client_ip(request),
    )
    return {
        "success": True,
        "message": f"Manual '{existing['title']}' deleted. Historical student enquiries and download records remain preserved.",
    }


# ---------------------------------------------------------------------------
# Admin Category Management
# ---------------------------------------------------------------------------

@app.get("/api/admin/categories")
def api_admin_list_categories(admin: dict[str, Any] = Depends(require_admin_api)):
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT c.*, COUNT(m.id) AS manual_count
            FROM manual_categories c
            LEFT JOIN manuals m ON m.category_id = c.id
            GROUP BY c.id
            ORDER BY c.display_order, c.name
            """
        ).fetchall()
    return {"categories": [dict(r) for r in rows]}


@app.post("/api/admin/categories", status_code=201)
def api_admin_create_category(payload: CategoryPayload, request: Request):
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    name = _clean_text(payload.name, 100)
    desc = _clean_text(payload.description or "", 400)
    slug = slugify(name)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    try:
        with get_db() as conn:
            cur = conn.execute(
                """
                INSERT INTO manual_categories (name, slug, description, display_order, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (name, slug, desc, payload.display_order or 0, 1 if payload.is_active else 0, now_str, now_str),
            )
            row = conn.execute("SELECT * FROM manual_categories WHERE id = ?", (cur.lastrowid,)).fetchone()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="A category with this name already exists.")

    log_admin_action(admin, "CATEGORY_CREATED", "manual_categories", str(row["id"]), name, _client_ip(request))
    return {"success": True, "category": dict(row)}


@app.put("/api/admin/categories/{cat_id}")
def api_admin_update_category(cat_id: int, payload: CategoryPayload, request: Request):
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    name = _clean_text(payload.name, 100)
    desc = _clean_text(payload.description or "", 400)
    slug = slugify(name)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    try:
        with get_db() as conn:
            existing = conn.execute("SELECT id FROM manual_categories WHERE id = ?", (cat_id,)).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="Category not found.")
            conn.execute(
                """
                UPDATE manual_categories
                SET name = ?, slug = ?, description = ?, display_order = ?, is_active = ?, updated_at = ?
                WHERE id = ?
                """,
                (name, slug, desc, payload.display_order or 0, 1 if payload.is_active else 0, now_str, cat_id),
            )
            conn.execute("UPDATE manuals SET category_name_snapshot = ? WHERE category_id = ?", (name, cat_id))
            row = conn.execute("SELECT * FROM manual_categories WHERE id = ?", (cat_id,)).fetchone()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Another category with this name already exists.")

    log_admin_action(admin, "CATEGORY_UPDATED", "manual_categories", str(cat_id), name, _client_ip(request))
    return {"success": True, "category": dict(row)}


@app.delete("/api/admin/categories/{cat_id}")
def api_admin_delete_category(cat_id: int, request: Request):
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    with get_db() as conn:
        existing = conn.execute("SELECT name FROM manual_categories WHERE id = ?", (cat_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Category not found.")
        conn.execute("DELETE FROM manual_categories WHERE id = ?", (cat_id,))

    log_admin_action(admin, "CATEGORY_DELETED", "manual_categories", str(cat_id), existing["name"], _client_ip(request))
    return {"success": True, "message": f"Category '{existing['name']}' deleted."}


# ---------------------------------------------------------------------------
# Admin Student Enquiry Management (Section C)
# ---------------------------------------------------------------------------

def _query_enquiries(
    search: str = "",
    course: str = "",
    location: str = "",
    status_filter: str = "",
    date_from: str = "",
    date_to: str = "",
) -> list[dict[str, Any]]:
    where = ["1=1"]
    params: list[Any] = []
    if search.strip():
        like = f"%{search.strip()}%"
        where.append("(full_name LIKE ? OR mobile_number LIKE ? OR email LIKE ? OR enquiry_id LIKE ?)")
        params.extend([like, like, like, like])
    if course.strip():
        where.append("course_interested = ?")
        params.append(course.strip())
    if location.strip():
        where.append("city_location LIKE ?")
        params.append(f"%{location.strip()}%")
    if status_filter.strip() in {"New", "Contacted", "Enrolled", "Follow-Up", "Closed"}:
        where.append("status = ?")
        params.append(status_filter.strip())
    if date_from.strip():
        where.append("SUBSTR(created_at, 1, 10) >= ?")
        params.append(date_from.strip())
    if date_to.strip():
        where.append("SUBSTR(created_at, 1, 10) <= ?")
        params.append(date_to.strip())

    sql = f"SELECT * FROM student_enquiries WHERE {' AND '.join(where)} ORDER BY id DESC"
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/admin/enquiries")
def api_admin_enquiries(
    search: str = Query(default="", max_length=120),
    course: str = Query(default="", max_length=150),
    location: str = Query(default="", max_length=120),
    status_filter: str = Query(default="", max_length=30),
    date_from: str = Query(default="", max_length=20),
    date_to: str = Query(default="", max_length=20),
    admin: dict[str, Any] = Depends(require_admin_api),
):
    rows = _query_enquiries(search, course, location, status_filter, date_from, date_to)
    with get_db() as conn:
        courses = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT course_interested FROM student_enquiries ORDER BY course_interested"
            ).fetchall()
        ]
    return {"enquiries": rows, "courses": courses, "count": len(rows)}


@app.patch("/api/admin/enquiries/{row_id}/status")
def api_admin_update_enquiry_status(row_id: int, payload: EnquiryStatusUpdate, request: Request):
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    if payload.status not in {"New", "Contacted", "Enrolled", "Follow-Up", "Closed"}:
        raise HTTPException(status_code=400, detail="Invalid enquiry status.")
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        existing = conn.execute("SELECT enquiry_id FROM student_enquiries WHERE id = ?", (row_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Enquiry not found.")
        conn.execute(
            "UPDATE student_enquiries SET status = ?, notes = ?, updated_at = ? WHERE id = ?",
            (payload.status, _clean_text(payload.notes or "", 2000), now_str, row_id),
        )

    log_admin_action(
        admin,
        "ENQUIRY_STATUS_UPDATED",
        "student_enquiries",
        existing["enquiry_id"],
        f"Status changed to {payload.status}",
        _client_ip(request),
    )
    return {"success": True, "message": f"Enquiry status updated to {payload.status}."}


@app.get("/api/admin/enquiries/export")
def api_admin_export_enquiries(
    search: str = Query(default=""),
    course: str = Query(default=""),
    location: str = Query(default=""),
    status_filter: str = Query(default=""),
    date_from: str = Query(default=""),
    date_to: str = Query(default=""),
    admin: dict[str, Any] = Depends(require_admin_api),
):
    rows = _query_enquiries(search, course, location, status_filter, date_from, date_to)
    stream = build_enquiries_excel(rows)
    fname = f"neural_nexus_student_enquiries_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    log_admin_action(admin, "EXPORT_ENQUIRIES_EXCEL", "student_enquiries", "", f"Exported {len(rows)} rows")
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ---------------------------------------------------------------------------
# Admin Manual Download Records & Export (Section D)
# ---------------------------------------------------------------------------

def _query_downloads(search: str = "", category: str = "", date_from: str = "", date_to: str = "") -> list[dict[str, Any]]:
    where = ["1=1"]
    params: list[Any] = []
    if search.strip():
        like = f"%{search.strip()}%"
        where.append(
            "(visitor_name LIKE ? OR mobile_number LIKE ? OR email LIKE ? OR manual_title_snapshot LIKE ? OR download_record_id LIKE ?)"
        )
        params.extend([like, like, like, like, like])
    if category.strip():
        where.append("category_name_snapshot = ?")
        params.append(category.strip())
    if date_from.strip():
        where.append("SUBSTR(created_at, 1, 10) >= ?")
        params.append(date_from.strip())
    if date_to.strip():
        where.append("SUBSTR(created_at, 1, 10) <= ?")
        params.append(date_to.strip())

    sql = f"SELECT * FROM manual_downloads WHERE {' AND '.join(where)} ORDER BY id DESC"
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/admin/downloads")
def api_admin_downloads(
    search: str = Query(default="", max_length=120),
    category: str = Query(default="", max_length=120),
    date_from: str = Query(default="", max_length=20),
    date_to: str = Query(default="", max_length=20),
    admin: dict[str, Any] = Depends(require_admin_api),
):
    rows = _query_downloads(search, category, date_from, date_to)
    with get_db() as conn:
        categories = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT category_name_snapshot FROM manual_downloads ORDER BY category_name_snapshot"
            ).fetchall()
        ]
    return {"downloads": rows, "categories": categories, "count": len(rows)}


@app.get("/api/admin/downloads/export")
def api_admin_export_downloads(
    search: str = Query(default=""),
    category: str = Query(default=""),
    date_from: str = Query(default=""),
    date_to: str = Query(default=""),
    admin: dict[str, Any] = Depends(require_admin_api),
):
    rows = _query_downloads(search, category, date_from, date_to)
    stream = build_downloads_excel(rows)
    fname = f"neural_nexus_manual_downloads_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    log_admin_action(admin, "EXPORT_DOWNLOADS_EXCEL", "manual_downloads", "", f"Exported {len(rows)} rows")
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ---------------------------------------------------------------------------
# Admin Website Settings CMS (Section E)
# ---------------------------------------------------------------------------

ALLOWED_SETTING_KEYS = {
    "institute_name",
    "tagline",
    "homepage_intro",
    "institute_description",
    "contact_number",
    "contact_email",
    "contact_location",
    "announcement_banner",
    "announcement_enabled",
    "footer_text",
    "courses_json",
}


@app.get("/api/admin/settings")
def api_admin_get_settings(admin: dict[str, Any] = Depends(require_admin_api)):
    with get_db() as conn:
        rows = conn.execute("SELECT setting_key, setting_value, setting_label, updated_at FROM website_settings").fetchall()
    return {"settings": {r["setting_key"]: dict(r) for r in rows}}


@app.put("/api/admin/settings")
def api_admin_update_settings(payload: SettingsUpdate, request: Request):
    admin = require_admin_api(request)
    verify_csrf(request, admin)

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    updated_keys: list[str] = []
    with get_db() as conn:
        for key, value in payload.settings.items():
            if key not in ALLOWED_SETTING_KEYS:
                continue
            val_str = str(value).strip()[:12000]
            if key == "courses_json":
                try:
                    parsed = json.loads(val_str)
                    if not isinstance(parsed, list):
                        raise ValueError("Must be a JSON array")
                except Exception:
                    raise HTTPException(status_code=400, detail="Featured Programs JSON must be a valid JSON array.")
            conn.execute(
                """
                INSERT INTO website_settings (setting_key, setting_value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value, updated_at = excluded.updated_at
                """,
                (key, val_str, now_str),
            )
            updated_keys.append(key)

    log_admin_action(
        admin,
        "SETTINGS_UPDATED",
        "website_settings",
        "",
        f"Updated keys: {', '.join(updated_keys)}",
        _client_ip(request),
    )
    return {"success": True, "updated_keys": updated_keys, "message": "Website content updated live."}


# ---------------------------------------------------------------------------
# Admin Database Backup & Recovery
# ---------------------------------------------------------------------------

@app.get("/api/admin/backup/download")
def api_admin_backup_download(request: Request, admin: dict[str, Any] = Depends(require_admin_api)):
    settings.ensure_directories()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = settings.BACKUPS_STORAGE_DIR / f"neural_nexus_backup_{ts}.db"

    # Flush WAL frames before copying so backup contains 100% of committed data
    checkpoint_db()

    # Safe online SQLite backup copy
    src = sqlite3.connect(str(settings.DATABASE_PATH))
    dst = sqlite3.connect(str(backup_path))
    with dst:
        src.backup(dst)
    dst.close()
    src.close()

    log_admin_action(admin, "DATABASE_BACKUP", "database", backup_path.name, "Downloaded SQLite backup", _client_ip(request))
    return FileResponse(
        str(backup_path),
        media_type="application/octet-stream",
        filename=backup_path.name,
    )
