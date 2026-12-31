"""PostgreSQL mixin for user accounts and hashed session tokens."""

from __future__ import annotations

import hmac
import re
import secrets
import time
import uuid
from typing import Any

from agentgate.accounts.models import UserPublic, UserRecord
from agentgate.accounts.store import (
    _EMAIL_RE,
    _SESSION_TTL_SECONDS,
    _hash_password,
    _hash_token,
    _now_iso,
    _public_user,
)
from agentgate.errors import ConfigError


class PostgresUsersMixin:
    """User registration, authentication, external OTP/OAuth2 login, and sessions."""

    _connect: Any
    _create_default_ws_and_env: Any
    _workspaces_for_user: Any

    def _row_to_user(self, row: tuple[Any, ...]) -> UserRecord:
        return UserRecord(
            id=str(row[0]),
            email=str(row[1]),
            name=str(row[2]),
            phone=str(row[3]) if row[3] is not None else None,
            auth_provider=str(row[4]),
            role=str(row[5]),
            password_hash=str(row[6]),
            salt=str(row[7]),
            created_at=str(row[8]),
        )

    def _issue_session(self, cur: Any, user_id: str) -> str:
        raw_token = f"ag_{secrets.token_urlsafe(32)}"
        cur.execute(
            "INSERT INTO ag_sessions (token_hash, user_id, created_at, expires_at) "
            "VALUES (%s, %s, %s, %s)",
            (_hash_token(raw_token), user_id, _now_iso(), time.time() + _SESSION_TTL_SECONDS),
        )
        return raw_token

    def register(self, email: str, name: str, password: str) -> dict[str, Any]:
        """Register a new user account in PostgreSQL."""
        clean_email = email.strip().lower()
        clean_name = name.strip()
        if not _EMAIL_RE.match(clean_email):
            raise ConfigError("Please enter a valid email address.")
        if not clean_name:
            raise ConfigError("Please enter your name.")
        if len(password) < 6:
            raise ConfigError("Password must be at least 6 characters.")

        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM ag_users WHERE email = %s", (clean_email,))
            if cur.fetchone() is not None:
                raise ConfigError("An account with this email already exists.")
            salt_hex = secrets.token_hex(16)
            user = UserRecord(
                id=f"usr-{uuid.uuid4().hex[:8]}",
                email=clean_email,
                name=clean_name,
                role="owner",
                password_hash=_hash_password(password, salt_hex),
                salt=salt_hex,
                created_at=_now_iso(),
            )
            cur.execute(
                "INSERT INTO ag_users "
                "(id, email, name, phone, auth_provider, role, password_hash, salt, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    user.id,
                    user.email,
                    user.name,
                    user.phone,
                    user.auth_provider,
                    user.role,
                    user.password_hash,
                    user.salt,
                    user.created_at,
                ),
            )
            ws = self._create_default_ws_and_env(cur, user)
            token = self._issue_session(cur, user.id)
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": [ws.model_dump(mode="json")],
            }

    def login(self, email: str, password: str) -> dict[str, Any]:
        """Authenticate an existing account and return a new session token."""
        clean_email = email.strip().lower()
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, email, name, phone, auth_provider, role, password_hash, salt, "
                "created_at FROM ag_users WHERE email = %s",
                (clean_email,),
            )
            row = cur.fetchone()
            if row is None:
                raise ConfigError("Invalid email or password.")
            user = self._row_to_user(row)
            expected = _hash_password(password, user.salt)
            if not hmac.compare_digest(expected, user.password_hash):
                raise ConfigError("Invalid email or password.")
            token = self._issue_session(cur, user.id)
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": self._workspaces_for_user(cur, user.id),
            }

    def login_or_create_external(
        self,
        *,
        provider: str,
        email: str | None = None,
        phone: str | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Find or create a user authenticated via OTP or OAuth2 and issue a session."""
        clean_email = (email or "").strip().lower()
        clean_phone = (phone or "").strip()
        if not clean_email and not clean_phone:
            raise ConfigError("External login requires an email or phone number.")
        synthetic_email = clean_email or f"{re.sub(r'[^0-9]+', '', clean_phone)}@phone.local"
        display_name = (name or "").strip() or (
            clean_email.split("@")[0] if clean_email else clean_phone
        )

        conn = self._connect()
        with conn.cursor() as cur:
            row = None
            if clean_email:
                cur.execute(
                    "SELECT id, email, name, phone, auth_provider, role, password_hash, salt, "
                    "created_at FROM ag_users WHERE email = %s",
                    (clean_email,),
                )
                row = cur.fetchone()
            if row is None and clean_phone:
                cur.execute(
                    "SELECT id, email, name, phone, auth_provider, role, password_hash, salt, "
                    "created_at FROM ag_users WHERE phone = %s",
                    (clean_phone,),
                )
                row = cur.fetchone()
            if row is None:
                salt_hex = secrets.token_hex(16)
                user = UserRecord(
                    id=f"usr-{uuid.uuid4().hex[:8]}",
                    email=synthetic_email,
                    name=display_name,
                    phone=clean_phone or None,
                    auth_provider=provider,
                    role="owner",
                    password_hash=_hash_password(secrets.token_urlsafe(24), salt_hex),
                    salt=salt_hex,
                    created_at=_now_iso(),
                )
                cur.execute(
                    "INSERT INTO ag_users "
                    "(id, email, name, phone, auth_provider, role, password_hash, salt, created_at)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        user.id,
                        user.email,
                        user.name,
                        user.phone,
                        user.auth_provider,
                        user.role,
                        user.password_hash,
                        user.salt,
                        user.created_at,
                    ),
                )
                self._create_default_ws_and_env(cur, user)
            else:
                user = self._row_to_user(row)
            token = self._issue_session(cur, user.id)
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": self._workspaces_for_user(cur, user.id),
            }

    def authenticate_token(self, raw_token: str) -> UserPublic | None:
        if not raw_token:
            return None
        tok_hash = _hash_token(raw_token)
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT s.expires_at, u.id, u.email, u.name, u.phone, u.auth_provider, "
                "u.role, u.password_hash, u.salt, u.created_at "
                "FROM ag_sessions s JOIN ag_users u ON u.id = s.user_id "
                "WHERE s.token_hash = %s",
                (tok_hash,),
            )
            row = cur.fetchone()
            if row is None:
                return None
            if float(row[0]) <= time.time():
                cur.execute("DELETE FROM ag_sessions WHERE token_hash = %s", (tok_hash,))
                return None
            return _public_user(self._row_to_user(row[1:]))

    def logout(self, raw_token: str) -> bool:
        if not raw_token:
            return False
        conn = self._connect()
        with conn.cursor() as cur:
            cur.execute("DELETE FROM ag_sessions WHERE token_hash = %s", (_hash_token(raw_token),))
            return bool(cur.rowcount and cur.rowcount > 0)
