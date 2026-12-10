"""External provider adapters (OTP delivery, push, payments).

DARBI ships without vendor accounts or secrets. Each integration is an
operator-configured HTTPS webhook: the operator points the environment
variable at their own gateway/relay (SMS aggregator, FCM relay, payment
service) which holds the real vendor credentials. Until configured, the
server fails closed in production instead of pretending a message was
sent or a payment was collected.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .config import is_production


class ProviderNotConfigured(RuntimeError):
    pass


class ProviderDeliveryError(RuntimeError):
    pass


def _webhook_url(env_name: str) -> str:
    return os.environ.get(env_name, "").strip()


def _post_webhook(url: str, payload: dict[str, Any], secret_env: str, timeout: float = 5.0) -> None:
    parsed = urllib.parse.urlparse(url)
    is_local = parsed.hostname in ("localhost", "127.0.0.1", "::1")
    if parsed.scheme != "https" and not (is_local and not is_production()):
        raise ProviderDeliveryError("Provider webhook must use HTTPS")
    if not parsed.hostname or parsed.username or parsed.password:
        raise ProviderDeliveryError("Provider webhook URL is invalid")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    secret = os.environ.get(secret_env, "").strip()
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(4096)
            if resp.status >= 300:
                raise ProviderDeliveryError(f"Provider webhook returned HTTP {resp.status}")
    except urllib.error.HTTPError as exc:
        raise ProviderDeliveryError(f"Provider webhook returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderDeliveryError("Provider webhook is unreachable") from exc


def otp_provider_configured() -> bool:
    return bool(_webhook_url("DARBI_OTP_WEBHOOK_URL"))


def send_otp(phone: str, code: str, role: str, expires_in_seconds: int) -> None:
    """Deliver an OTP through the operator's SMS/WhatsApp relay webhook."""
    url = _webhook_url("DARBI_OTP_WEBHOOK_URL")
    if not url:
        raise ProviderNotConfigured("DARBI_OTP_WEBHOOK_URL is not configured")
    _post_webhook(
        url,
        {
            "type": "otp",
            "phone": phone,
            "code": code,
            "role": role,
            "expires_in_seconds": expires_in_seconds,
            "message_ar": f"رمز التحقق في داربي: {code}",
        },
        "DARBI_OTP_WEBHOOK_SECRET",
    )


def push_provider_configured() -> bool:
    return bool(_webhook_url("DARBI_PUSH_WEBHOOK_URL"))


def send_push(user_id: int, fcm_token: str | None, title: str, body: str, data: dict[str, Any]) -> bool:
    """Best-effort push via operator relay. Returns False when unconfigured."""
    url = _webhook_url("DARBI_PUSH_WEBHOOK_URL")
    if not url or not fcm_token:
        return False
    _post_webhook(
        url,
        {"type": "push", "user_id": user_id, "fcm_token": fcm_token,
         "title": title, "body": body, "data": data},
        "DARBI_PUSH_WEBHOOK_SECRET",
        timeout=3.0,
    )
    return True


def online_payment_configured() -> bool:
    """True only when the operator has wired a real payment gateway relay.

    Zain Cash / Qi Card / card top-ups must never be marked paid without a
    verified gateway callback, so callers reject those methods until this
    is configured (sandbox mode excepted, outside production).
    """
    return bool(_webhook_url("DARBI_PAYMENT_WEBHOOK_URL"))
