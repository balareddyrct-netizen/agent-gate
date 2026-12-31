"""Security protocols: rate limiting, hashed OTP challenges, and OAuth2 helpers."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import smtplib
import threading
import time
from collections import deque
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlencode

import httpx

from agentgate.errors import ConfigError

_OTP_TTL_SECONDS = 300.0  # 5 minutes
_OTP_MAX_ATTEMPTS = 5
_OAUTH_STATE_TTL_SECONDS = 600.0  # 10 minutes


def is_production_env() -> bool:
    """Return True when AGENTGATE_ENV indicates a production deployment."""
    return os.environ.get("AGENTGATE_ENV", "").strip().lower() in ("production", "prod")


def is_dev_otp_enabled() -> bool:
    """Return True only when AGENTGATE_DEV_OTP=1 is explicitly set outside production."""
    if is_production_env():
        return False
    return os.environ.get("AGENTGATE_DEV_OTP", "").strip() == "1"


class RateLimitExceededError(Exception):
    """Raised when a client exceeds a sliding-window rate limit."""

    def __init__(self, message: str, retry_after_seconds: int) -> None:
        super().__init__(message)
        self.retry_after_seconds = max(1, retry_after_seconds)


class RateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def check(self, key: str, *, max_requests: int, window_seconds: float) -> None:
        """Record a hit for `key` or raise RateLimitExceededError if over limit."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = int(window_seconds - (now - bucket[0])) + 1
                raise RateLimitExceededError(
                    f"Too many requests. Try again in {retry_after}s.",
                    retry_after_seconds=retry_after,
                )
            bucket.append(now)


@dataclass
class _OtpChallenge:
    channel: str
    target: str
    code_hash: str
    salt: str
    expires_at: float
    attempts: int = 0


def _hash_code(code: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{code}".encode()).hexdigest()


def _send_email_smtp(to_email: str, code: str) -> bool:
    """Send OTP via SMTP if configured; returns True when actually sent."""
    host = os.environ.get("SMTP_HOST", "").strip()
    if not host:
        return False
    port = int(os.environ.get("SMTP_PORT", "587"))
    username = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip()
    sender = os.environ.get("SMTP_FROM", username or "noreply@agentgate.local").strip()

    msg = EmailMessage()
    msg["Subject"] = f"Your AgentGate Studio verification code: {code}"
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(
        f"Your AgentGate Studio verification code is: {code}\n\n"
        "This code expires in 5 minutes. If you did not request it, ignore this email."
    )
    with smtplib.SMTP(host, port, timeout=10.0) as smtp:
        smtp.starttls()
        if username and password:
            smtp.login(username, password)
        smtp.send_message(msg)
    return True


def _send_sms_twilio(to_phone: str, code: str) -> bool:
    """Send OTP via Twilio REST API if configured; returns True when actually sent."""
    sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
    token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
    from_number = os.environ.get("TWILIO_FROM_NUMBER", "").strip()
    if not (sid and token and from_number):
        return False
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    with httpx.Client(timeout=10.0) as client:
        resp = client.post(
            url,
            auth=(sid, token),
            data={
                "From": from_number,
                "To": to_phone,
                "Body": f"AgentGate Studio code: {code} (expires in 5 min).",
            },
        )
        if resp.status_code >= 400:
            raise ConfigError(f"SMS provider rejected request ({resp.status_code}).")
    return True


class OtpManager:
    """Hashed, expiring, attempt-limited OTP challenge manager."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._challenges: dict[tuple[str, str], _OtpChallenge] = {}

    def issue(self, channel: str, target: str) -> dict[str, Any]:
        """Generate and deliver a 6-digit OTP; returns delivery status."""
        norm_channel = channel.strip().lower()
        norm_target = target.strip().lower() if norm_channel == "email" else target.strip()
        if norm_channel not in ("email", "phone"):
            raise ConfigError("OTP channel must be 'email' or 'phone'.")
        if norm_channel == "email" and "@" not in norm_target:
            raise ConfigError("Please enter a valid email address.")
        if (
            norm_channel == "phone"
            and len(norm_target.replace("+", "").replace("-", "").replace(" ", "")) < 7
        ):
            raise ConfigError("Please enter a valid phone number.")

        code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(12)
        now = time.time()
        challenge = _OtpChallenge(
            channel=norm_channel,
            target=norm_target,
            code_hash=_hash_code(code, salt),
            salt=salt,
            expires_at=now + _OTP_TTL_SECONDS,
        )
        with self._lock:
            # Prune expired challenges to prevent unbounded memory growth.
            for k in [key for key, val in self._challenges.items() if val.expires_at <= now]:
                del self._challenges[k]
            self._challenges[(norm_channel, norm_target)] = challenge

        delivered = False
        if norm_channel == "email":
            delivered = _send_email_smtp(norm_target, code)
        else:
            delivered = _send_sms_twilio(norm_target, code)

        dev_otp = is_dev_otp_enabled()
        if not delivered and not dev_otp:
            with self._lock:
                self._challenges.pop((norm_channel, norm_target), None)
            provider_name = "Email (SMTP)" if norm_channel == "email" else "SMS (Twilio)"
            raise ConfigError(
                f"{provider_name} provider is not configured on this server. "
                "Configure provider credentials or set AGENTGATE_DEV_OTP=1 for local dev only."
            )

        result: dict[str, Any] = {
            "sent": True,
            "channel": norm_channel,
            "target": norm_target,
            "expires_in_seconds": int(_OTP_TTL_SECONDS),
            "provider_delivered": delivered,
        }
        # Fail closed: expose preview code ONLY when AGENTGATE_DEV_OTP=1 outside production.
        if not delivered and dev_otp:
            result["dev_code"] = code
        return result

    def verify(self, channel: str, target: str, code: str) -> bool:
        """Verify an OTP code once; raises ConfigError on expiry, lockout, or mismatch."""
        norm_channel = channel.strip().lower()
        norm_target = target.strip().lower() if norm_channel == "email" else target.strip()
        key = (norm_channel, norm_target)
        with self._lock:
            ch = self._challenges.get(key)
            if ch is None:
                raise ConfigError("No active verification code found. Please request a new code.")
            if ch.expires_at <= time.time():
                del self._challenges[key]
                raise ConfigError("Verification code expired. Please request a new code.")
            if ch.attempts >= _OTP_MAX_ATTEMPTS:
                del self._challenges[key]
                raise ConfigError("Too many failed attempts. Please request a new code.")
            ch.attempts += 1
            expected = _hash_code(code.strip(), ch.salt)
            if not hmac.compare_digest(expected, ch.code_hash):
                remaining = max(0, _OTP_MAX_ATTEMPTS - ch.attempts)
                raise ConfigError(f"Invalid verification code ({remaining} attempt(s) left).")
            del self._challenges[key]
            return True


class OAuthService:
    """Google & GitHub OAuth2 helper with CSRF state validation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: dict[str, tuple[str, float]] = {}

    @staticmethod
    def provider_status() -> dict[str, Any]:
        return {
            "google": bool(
                os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET")
            ),
            "github": bool(
                os.environ.get("GITHUB_CLIENT_ID") and os.environ.get("GITHUB_CLIENT_SECRET")
            ),
            "email_otp": True,
            "phone_otp": True,
            "smtp_configured": bool(os.environ.get("SMTP_HOST")),
            "sms_configured": bool(
                os.environ.get("TWILIO_ACCOUNT_SID")
                and os.environ.get("TWILIO_AUTH_TOKEN")
                and os.environ.get("TWILIO_FROM_NUMBER")
            ),
        }

    def create_auth_url(self, provider: str, redirect_uri: str) -> dict[str, str]:
        prov = provider.strip().lower()
        state = secrets.token_urlsafe(24)
        now = time.time()
        with self._lock:
            for k in [key for key, (_, exp) in self._states.items() if exp <= now]:
                del self._states[k]
            self._states[state] = (prov, now + _OAUTH_STATE_TTL_SECONDS)

        if prov == "google":
            client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
            if not client_id:
                raise ConfigError(
                    "Google OAuth is not configured yet. Set GOOGLE_CLIENT_ID and "
                    "GOOGLE_CLIENT_SECRET in your server environment."
                )
            params = {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "access_type": "online",
            }
            return {
                "url": f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}",
                "state": state,
            }

        if prov == "github":
            client_id = os.environ.get("GITHUB_CLIENT_ID", "").strip()
            if not client_id:
                raise ConfigError(
                    "GitHub OAuth is not configured yet. Set GITHUB_CLIENT_ID and "
                    "GITHUB_CLIENT_SECRET in your server environment."
                )
            params = {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "scope": "read:user user:email",
                "state": state,
            }
            return {
                "url": f"https://github.com/login/oauth/authorize?{urlencode(params)}",
                "state": state,
            }

        raise ConfigError(f"Unsupported OAuth provider '{provider}'.")

    def consume_state(self, state: str, expected_provider: str) -> None:
        with self._lock:
            entry = self._states.pop(state, None)
        if entry is None:
            raise ConfigError("Invalid or expired OAuth state parameter.")
        prov, expires_at = entry
        if prov != expected_provider or expires_at <= time.time():
            raise ConfigError("OAuth state validation failed.")

    def exchange_code(
        self, provider: str, code: str, state: str, redirect_uri: str
    ) -> dict[str, str]:
        """Validate CSRF state, exchange auth code, and return {email, name}."""
        prov = provider.strip().lower()
        self.consume_state(state, prov)

        if prov == "google":
            cid = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
            csec = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
            with httpx.Client(timeout=15.0) as client:
                tok_resp = client.post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "code": code,
                        "client_id": cid,
                        "client_secret": csec,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code",
                    },
                )
                if tok_resp.status_code >= 400:
                    raise ConfigError("Google token exchange failed.")
                access_token = str(tok_resp.json().get("access_token") or "")
                info_resp = client.get(
                    "https://www.googleapis.com/oauth2/v3/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if info_resp.status_code >= 400:
                    raise ConfigError("Failed to fetch Google profile.")
                info = info_resp.json()
                email = str(info.get("email") or "").strip().lower()
                name = str(info.get("name") or email.split("@")[0]).strip()
                if not email:
                    raise ConfigError("Google account did not return an email address.")
                return {"email": email, "name": name}

        if prov == "github":
            cid = os.environ.get("GITHUB_CLIENT_ID", "").strip()
            csec = os.environ.get("GITHUB_CLIENT_SECRET", "").strip()
            with httpx.Client(timeout=15.0) as client:
                tok_resp = client.post(
                    "https://github.com/login/oauth/access_token",
                    headers={"Accept": "application/json"},
                    data={
                        "client_id": cid,
                        "client_secret": csec,
                        "code": code,
                        "redirect_uri": redirect_uri,
                    },
                )
                if tok_resp.status_code >= 400:
                    raise ConfigError("GitHub token exchange failed.")
                access_token = str(tok_resp.json().get("access_token") or "")
                gh_headers = {
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                }
                user_resp = client.get("https://api.github.com/user", headers=gh_headers)
                if user_resp.status_code >= 400:
                    raise ConfigError("Failed to fetch GitHub profile.")
                user_data = user_resp.json()
                email = str(user_data.get("email") or "").strip().lower()
                if not email:
                    emails_resp = client.get(
                        "https://api.github.com/user/emails", headers=gh_headers
                    )
                    if emails_resp.status_code == 200:
                        for row in emails_resp.json():
                            if isinstance(row, dict) and row.get("primary") and row.get("email"):
                                email = str(row["email"]).strip().lower()
                                break
                if not email:
                    login = str(user_data.get("login") or "github-user")
                    email = f"{login}@users.noreply.github.com"
                name = str(user_data.get("name") or user_data.get("login") or email).strip()
                return {"email": email, "name": name}

        raise ConfigError(f"Unsupported OAuth provider '{provider}'.")
