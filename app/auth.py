"""Security utilities: salted scrypt password hashing, server-side sessions, CSRF, and rate limiting."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import HTTPException, Request, status

from app.config import settings
from app.database import get_db

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32


def hash_password(password: str) -> str:
    """Hash a password using salted scrypt (no external package required)."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    try:
        scheme, n_s, r_s, p_s, salt_hex, hash_hex = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def validate_password_strength(password: str) -> Optional[str]:
    """Return an error message if password does not meet minimum policy, else None."""
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_special = any(not c.isalnum() for c in password)
    if not (has_upper and has_lower and has_digit and has_special):
        return "Password must include uppercase, lowercase, a number, and a special character."
    return None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _parse_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def create_session(admin_user_id: int, ip_address: str, user_agent: str) -> tuple[str, str]:
    """Create a new server-side admin session and return (session_id, csrf_token)."""
    session_id = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    now = _utc_now()
    expires = now + timedelta(minutes=settings.SESSION_TIMEOUT_MINUTES)

    with get_db() as conn:
        # Clean up expired sessions opportunistically
        conn.execute("DELETE FROM admin_sessions WHERE expires_at <= ?", (_fmt(now),))
        conn.execute(
            """
            INSERT INTO admin_sessions (
                session_id, admin_user_id, csrf_token, ip_address, user_agent,
                created_at, last_active_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                admin_user_id,
                csrf_token,
                ip_address[:100],
                user_agent[:300],
                _fmt(now),
                _fmt(now),
                _fmt(expires),
            ),
        )
    return session_id, csrf_token


def delete_session(session_id: Optional[str]) -> None:
    if not session_id:
        return
    with get_db() as conn:
        conn.execute("DELETE FROM admin_sessions WHERE session_id = ?", (session_id,))


def delete_all_user_sessions(admin_user_id: int, except_session_id: Optional[str] = None) -> None:
    with get_db() as conn:
        if except_session_id:
            conn.execute(
                "DELETE FROM admin_sessions WHERE admin_user_id = ? AND session_id != ?",
                (admin_user_id, except_session_id),
            )
        else:
            conn.execute("DELETE FROM admin_sessions WHERE admin_user_id = ?", (admin_user_id,))


def get_current_admin(request: Request) -> Optional[dict[str, Any]]:
    """Validate session cookie, enforce inactivity expiration, and slide timeout."""
    session_id = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not session_id:
        return None

    now = _utc_now()
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT s.session_id, s.csrf_token, s.expires_at,
                   u.id AS user_id, u.username, u.full_name, u.must_change_password, u.last_login_at
            FROM admin_sessions s
            JOIN admin_users u ON u.id = s.admin_user_id
            WHERE s.session_id = ?
            """,
            (session_id,),
        ).fetchone()
        if not row:
            return None

        expires_at = _parse_dt(row["expires_at"])
        if not expires_at or expires_at <= now:
            conn.execute("DELETE FROM admin_sessions WHERE session_id = ?", (session_id,))
            return None

        # Slide inactivity expiration window
        new_expires = now + timedelta(minutes=settings.SESSION_TIMEOUT_MINUTES)
        conn.execute(
            "UPDATE admin_sessions SET last_active_at = ?, expires_at = ? WHERE session_id = ?",
            (_fmt(now), _fmt(new_expires), session_id),
        )

        return {
            "session_id": row["session_id"],
            "csrf_token": row["csrf_token"],
            "user_id": row["user_id"],
            "username": row["username"],
            "full_name": row["full_name"],
            "must_change_password": bool(row["must_change_password"]),
            "last_login_at": row["last_login_at"],
        }


def require_admin_api(request: Request, allow_password_change_pending: bool = False) -> dict[str, Any]:
    """Dependency for protected admin API routes."""
    admin = get_current_admin(request)
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in as Admin.",
        )
    if admin["must_change_password"] and not allow_password_change_pending:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial password must be changed before accessing the dashboard.",
        )
    return admin


def verify_csrf(request: Request, admin: dict[str, Any]) -> None:
    """Verify CSRF header token for state-changing admin API requests."""
    token = request.headers.get("X-CSRF-Token", "")
    if not token or not hmac.compare_digest(token, admin["csrf_token"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing security token (CSRF). Please refresh and try again.",
        )


def log_admin_action(
    admin: Optional[dict[str, Any]],
    action: str,
    entity_type: str = "",
    entity_id: str = "",
    details: str = "",
    ip_address: str = "",
) -> None:
    """Append an audit log entry."""
    username = admin["username"] if admin else "system"
    user_id = admin["user_id"] if admin else None
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO admin_activity_logs (
                admin_user_id, admin_username, action, entity_type, entity_id, details, ip_address
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, username, action, entity_type, str(entity_id), details[:1000], ip_address[:100]),
        )


def check_login_lockout(locked_until_raw: Optional[str]) -> Optional[int]:
    """Return remaining lockout seconds if locked, else None."""
    locked_until = _parse_dt(locked_until_raw)
    if not locked_until:
        return None
    remaining = (locked_until - _utc_now()).total_seconds()
    return int(remaining) if remaining > 0 else None


def record_failed_login(user_id: int, current_attempts: int) -> Optional[str]:
    """Increment failed attempts and lock account when threshold reached."""
    new_attempts = current_attempts + 1
    locked_until_str: Optional[str] = None
    if new_attempts >= settings.MAX_LOGIN_ATTEMPTS:
        locked_until_str = _fmt(_utc_now() + timedelta(minutes=settings.LOCKOUT_MINUTES))
    with get_db() as conn:
        conn.execute(
            """
            UPDATE admin_users
            SET failed_attempts = ?, locked_until = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_attempts, locked_until_str, _fmt(_utc_now()), user_id),
        )
    return locked_until_str


def clear_failed_logins(user_id: int) -> None:
    now_str = _fmt(_utc_now())
    with get_db() as conn:
        conn.execute(
            """
            UPDATE admin_users
            SET failed_attempts = 0, locked_until = NULL, last_login_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (now_str, now_str, user_id),
        )
