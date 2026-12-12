"""
School-student credentials (ADR-015).

Each school student is a real Supabase Auth user, so the existing direct-
student flow (verify_token, attempts.student_id, RLS auth.uid()) works as-is.

  email    = <school_id>.<sha256(roll)[:16]>@STUDENT_EMAIL_DOMAIN   (synthetic, never mailed)
  password = HMAC-SHA256(STUDENT_PIN_PEPPER, "<school_id>:<ROLL>:<pin>")

The PIN alone is not the Supabase password: without the server-side pepper an
attacker can't brute-force PINs against Supabase directly, only through our
login endpoint, which locks a roll number after repeated failures. PINs are
never stored — Supabase holds only a bcrypt hash of the derived password.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
from uuid import UUID

from supabase import create_client

from app.config import settings

PIN_LENGTH = 6
MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15


class StudentAuthConfigError(RuntimeError):
    pass


def generate_pin() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(PIN_LENGTH))


def synthetic_email(school_id: UUID, roll_number: str) -> str:
    roll_hash = hashlib.sha256(roll_number.strip().upper().encode()).hexdigest()[:16]
    return f"{UUID(str(school_id)).hex}.{roll_hash}@{settings.STUDENT_EMAIL_DOMAIN}"


def derive_password(school_id: UUID, roll_number: str, pin: str, pepper: str | None = None) -> str:
    pepper = settings.STUDENT_PIN_PEPPER if pepper is None else pepper
    if not pepper or len(pepper) < 32:
        raise StudentAuthConfigError("STUDENT_PIN_PEPPER must be set (min 32 chars)")
    msg = f"{UUID(str(school_id))}:{roll_number.strip().upper()}:{pin}".encode()
    return hmac.new(pepper.encode(), msg, hashlib.sha256).hexdigest()


class SupabaseStudentAuth:
    """Thin async wrapper over the (sync) supabase-py admin client.

    A fresh client per call: sign_in stores session state on the client object,
    which must never leak between requests.
    """

    def _client(self):
        return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)

    async def create_user(self, email: str, password: str, full_name: str) -> UUID:
        def _do():
            resp = self._client().auth.admin.create_user({
                "email": email,
                "password": password,
                "email_confirm": True,
                "user_metadata": {"full_name": full_name},
            })
            return UUID(str(resp.user.id))
        return await asyncio.to_thread(_do)

    async def delete_user(self, user_id: UUID) -> None:
        await asyncio.to_thread(lambda: self._client().auth.admin.delete_user(str(user_id)))

    async def set_password(self, user_id: UUID, password: str) -> None:
        await asyncio.to_thread(
            lambda: self._client().auth.admin.update_user_by_id(str(user_id), {"password": password})
        )

    async def sign_in(self, email: str, password: str) -> dict | None:
        """Returns session tokens, or None on bad credentials."""
        def _do():
            try:
                resp = self._client().auth.sign_in_with_password({"email": email, "password": password})
            except Exception:
                return None
            s = resp.session
            if s is None:
                return None
            return {"access_token": s.access_token, "refresh_token": s.refresh_token, "expires_in": s.expires_in}
        return await asyncio.to_thread(_do)


student_auth = SupabaseStudentAuth()
