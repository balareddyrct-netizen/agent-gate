"""Thread-safe atomic JSON store for accounts, sessions, workspaces, and environments."""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentgate.accounts.models import (
    EnvVarItem,
    ServerEnvironment,
    SessionRecord,
    UserPublic,
    UserRecord,
    Workspace,
)
from agentgate.errors import ConfigError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SESSION_TTL_SECONDS = 7 * 24 * 60 * 60  # 7 days
_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _hash_password(password: str, salt_hex: str) -> str:
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=bytes.fromhex(salt_hex),
        n=2**14,
        r=8,
        p=1,
    )
    return dk.hex()


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _public_user(user: UserRecord) -> UserPublic:
    return UserPublic(
        id=user.id,
        email=user.email,
        name=user.name,
        phone=user.phone,
        auth_provider=user.auth_provider,
        role=user.role,
        created_at=user.created_at,
    )


class AccountStore:
    """Atomic file-backed store for user accounts, sessions, workspaces, and environments."""

    def __init__(self, accounts_dir: Path) -> None:
        self.accounts_dir = accounts_dir
        self.state_file = accounts_dir / "state.json"
        self._lock = threading.Lock()
        self._users: dict[str, UserRecord] = {}
        self._sessions: dict[str, SessionRecord] = {}
        self._workspaces: dict[str, Workspace] = {}
        self._environments: dict[str, ServerEnvironment] = {}
        self._load()

    def _load(self) -> None:
        if not self.state_file.exists():
            return
        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(raw, dict):
            return
        for u in raw.get("users", []):
            with contextlib.suppress(Exception):
                rec = UserRecord.model_validate(u)
                self._users[rec.id] = rec
        for s in raw.get("sessions", []):
            with contextlib.suppress(Exception):
                sess = SessionRecord.model_validate(s)
                if sess.expires_at > time.time():
                    self._sessions[sess.token_hash] = sess
        for w in raw.get("workspaces", []):
            with contextlib.suppress(Exception):
                ws = Workspace.model_validate(w)
                self._workspaces[ws.id] = ws
        for e in raw.get("environments", []):
            with contextlib.suppress(Exception):
                env = ServerEnvironment.model_validate(e)
                self._environments[env.id] = env

    def _save(self) -> None:
        self.accounts_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "users": [u.model_dump(mode="json") for u in self._users.values()],
            "sessions": [s.model_dump(mode="json") for s in self._sessions.values()],
            "workspaces": [w.model_dump(mode="json") for w in self._workspaces.values()],
            "environments": [e.model_dump(mode="json") for e in self._environments.values()],
        }
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self.state_file)

    def _create_default_workspace_and_env(self, user: UserRecord) -> Workspace:
        ws_id = f"ws-{uuid.uuid4().hex[:8]}"
        first_name = user.name.strip().split()[0] if user.name.strip() else "My"
        ws = Workspace(
            id=ws_id,
            name=f"{first_name}'s Workspace",
            owner_id=user.id,
            member_ids=[user.id],
            created_at=_now_iso(),
        )
        self._workspaces[ws.id] = ws

        env = ServerEnvironment(
            id=f"env-{uuid.uuid4().hex[:8]}",
            workspace_id=ws.id,
            name="Development",
            variables=[
                EnvVarItem(key="order_id", value="ORD-1042", secret=False),
                EnvVarItem(key="api_token", value="", secret=True),
            ],
            updated_at=_now_iso(),
        )
        self._environments[env.id] = env
        return ws

    def _issue_session(self, user_id: str) -> str:
        raw_token = f"ag_{secrets.token_urlsafe(32)}"
        rec = SessionRecord(
            token_hash=_hash_token(raw_token),
            user_id=user_id,
            created_at=_now_iso(),
            expires_at=time.time() + _SESSION_TTL_SECONDS,
        )
        self._sessions[rec.token_hash] = rec
        return raw_token

    def register(self, email: str, name: str, password: str) -> dict[str, Any]:
        """Register a new user account, default workspace, and session token."""
        clean_email = email.strip().lower()
        clean_name = name.strip()
        if not _EMAIL_RE.match(clean_email):
            raise ConfigError("Please enter a valid email address.")
        if not clean_name:
            raise ConfigError("Please enter your name.")
        if len(password) < 6:
            raise ConfigError("Password must be at least 6 characters.")

        with self._lock:
            if any(u.email == clean_email for u in self._users.values()):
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
            self._users[user.id] = user
            ws = self._create_default_workspace_and_env(user)
            token = self._issue_session(user.id)
            self._save()
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": [ws.model_dump(mode="json")],
            }

    def login(self, email: str, password: str) -> dict[str, Any]:
        """Authenticate an existing account and return a new session token."""
        clean_email = email.strip().lower()
        with self._lock:
            user = next((u for u in self._users.values() if u.email == clean_email), None)
            if user is None:
                raise ConfigError("Invalid email or password.")
            expected = _hash_password(password, user.salt)
            if not hmac.compare_digest(expected, user.password_hash):
                raise ConfigError("Invalid email or password.")
            token = self._issue_session(user.id)
            self._save()
            workspaces = [
                w.model_dump(mode="json")
                for w in self._workspaces.values()
                if user.id in w.member_ids
            ]
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": workspaces,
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

        with self._lock:
            user: UserRecord | None = None
            if clean_email:
                user = next((u for u in self._users.values() if u.email == clean_email), None)
            if user is None and clean_phone:
                user = next((u for u in self._users.values() if u.phone == clean_phone), None)
            if user is None:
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
                self._users[user.id] = user
                self._create_default_workspace_and_env(user)
            token = self._issue_session(user.id)
            self._save()
            workspaces = [
                w.model_dump(mode="json")
                for w in self._workspaces.values()
                if user.id in w.member_ids
            ]
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": workspaces,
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
        display_name = (
            (name or "").strip()
            or (clean_email.split("@")[0] if clean_email else clean_phone)
        )

        with self._lock:
            user: UserRecord | None = None
            if clean_email:
                user = next((u for u in self._users.values() if u.email == clean_email), None)
            if user is None and clean_phone:
                user = next((u for u in self._users.values() if u.phone == clean_phone), None)
            if user is None:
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
                self._users[user.id] = user
                self._create_default_workspace_and_env(user)
            token = self._issue_session(user.id)
            self._save()
            workspaces = [
                w.model_dump(mode="json")
                for w in self._workspaces.values()
                if user.id in w.member_ids
            ]
            return {
                "token": token,
                "user": _public_user(user).model_dump(mode="json"),
                "workspaces": workspaces,
            }

    def authenticate_token(self, raw_token: str) -> UserPublic | None:
        """Validate a bearer session token and return the public user profile if valid."""
        if not raw_token:
            return None
        tok_hash = _hash_token(raw_token)
        with self._lock:
            sess = self._sessions.get(tok_hash)
            if sess is None:
                return None
            if sess.expires_at <= time.time():
                del self._sessions[tok_hash]
                self._save()
                return None
            user = self._users.get(sess.user_id)
            if user is None:
                return None
            return _public_user(user)

    def logout(self, raw_token: str) -> bool:
        """Revoke a session token."""
        if not raw_token:
            return False
        tok_hash = _hash_token(raw_token)
        with self._lock:
            existed = self._sessions.pop(tok_hash, None) is not None
            if existed:
                self._save()
            return existed

    def list_workspaces(self, user_id: str | None = None) -> list[Workspace]:
        """List workspaces visible to the user (or all when unauthenticated admin mode)."""
        with self._lock:
            if user_id is None:
                return list(self._workspaces.values())
            return [w for w in self._workspaces.values() if user_id in w.member_ids]

    def create_workspace(self, name: str, owner_id: str = "local") -> Workspace:
        """Create a new workspace and seed a default Development environment."""
        clean_name = name.strip()
        if not clean_name:
            raise ConfigError("Workspace name is required.")
        with self._lock:
            ws = Workspace(
                id=f"ws-{uuid.uuid4().hex[:8]}",
                name=clean_name,
                owner_id=owner_id,
                member_ids=[owner_id],
                created_at=_now_iso(),
            )
            self._workspaces[ws.id] = ws
            env = ServerEnvironment(
                id=f"env-{uuid.uuid4().hex[:8]}",
                workspace_id=ws.id,
                name="Development",
                variables=[EnvVarItem(key="order_id", value="ORD-1042", secret=False)],
                updated_at=_now_iso(),
            )
            self._environments[env.id] = env
            self._save()
            return ws

    def delete_workspace(self, workspace_id: str, user_id: str | None = None) -> bool:
        """Delete a workspace and its environments."""
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        with self._lock:
            ws = self._workspaces.get(workspace_id)
            if ws is None:
                return False
            if user_id is not None and ws.owner_id != user_id:
                raise ConfigError("Only the workspace owner can delete this workspace.")
            del self._workspaces[workspace_id]
            for env_id in [
                eid for eid, e in self._environments.items() if e.workspace_id == workspace_id
            ]:
                del self._environments[env_id]
            self._save()
            return True

    def list_environments(self, workspace_id: str) -> list[ServerEnvironment]:
        """List all environments belonging to a workspace."""
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        with self._lock:
            return [e for e in self._environments.values() if e.workspace_id == workspace_id]

    def save_environment(self, workspace_id: str, data: dict[str, Any]) -> ServerEnvironment:
        """Create or update an environment inside a workspace."""
        if not _SAFE_ID_RE.match(workspace_id):
            raise ConfigError(f"Invalid workspace id '{workspace_id}'")
        with self._lock:
            if workspace_id not in self._workspaces:
                raise ConfigError(f"Workspace '{workspace_id}' not found.")
            raw_id = str(data.get("id") or "").strip()
            env_id = (
                raw_id if raw_id and _SAFE_ID_RE.match(raw_id) else f"env-{uuid.uuid4().hex[:8]}"
            )
            name = str(data.get("name") or "").strip()
            if not name:
                raise ConfigError("Environment name is required.")
            raw_vars = data.get("variables") or []
            if not isinstance(raw_vars, list):
                raise ConfigError("'variables' must be a list.")
            variables = [EnvVarItem.model_validate(v) for v in raw_vars]
            env = ServerEnvironment(
                id=env_id,
                workspace_id=workspace_id,
                name=name,
                variables=variables,
                updated_at=_now_iso(),
            )
            self._environments[env.id] = env
            self._save()
            return env

    def delete_environment(self, workspace_id: str, env_id: str) -> bool:
        """Delete an environment inside a workspace."""
        if not _SAFE_ID_RE.match(workspace_id) or not _SAFE_ID_RE.match(env_id):
            raise ConfigError("Invalid workspace or environment id.")
        with self._lock:
            env = self._environments.get(env_id)
            if env is None or env.workspace_id != workspace_id:
                return False
            del self._environments[env_id]
            self._save()
            return True
