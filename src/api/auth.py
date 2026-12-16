from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

COOKIE_SESSION = "jobpilot_session"
DUREE_SESSION_S = 7 * 24 * 3600


class ConfigurationAuthIncomplete(RuntimeError):
    """Un seul des deux identifiants UI est défini : on refuse d'ouvrir l'API."""


def _reglages() -> Any:
    from src.config import Settings

    return Settings()


def _valeurs_ui() -> tuple[str, str]:
    reglages = _reglages()
    return (
        str(reglages.jobpilot_ui_user or "").strip(),
        str(reglages.jobpilot_ui_password or "").strip(),
    )


def _b64url_encode(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode("ascii")


def _b64url_decode(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def identifiants_attendus() -> tuple[str, str] | None:
    user, password = _valeurs_ui()
    if user and password:
        return user, password
    if user or password:
        raise ConfigurationAuthIncomplete(
            "Configuration d'authentification incomplète : définissez "
            "JOBPILOT_UI_USER et JOBPILOT_UI_PASSWORD ensemble."
        )
    return None


def auth_requise() -> bool:
    return identifiants_attendus() is not None


def secret_session() -> bytes:
    secret = str(_reglages().jobpilot_session_secret or "").strip()
    if secret:
        return secret.encode("utf-8")
    _, password = identifiants_attendus() or ("", "jobpilot-dev")
    return hashlib.sha256(password.encode("utf-8")).digest()


def _signer(payload_b64: str) -> str:
    return _b64url_encode(
        hmac.new(secret_session(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    )


def creer_token(user: str, *, duree: int = DUREE_SESSION_S) -> str:
    payload = {"sub": user, "exp": int(time.time()) + duree}
    payload_b64 = _b64url_encode(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    return f"{payload_b64}.{_signer(payload_b64)}"


def verifier_token(token: str | None) -> str | None:
    if not isinstance(token, str) or "." not in token:
        return None
    try:
        payload_b64, signature = token.split(".", 1)
        attendu = _signer(payload_b64)
        if not hmac.compare_digest(signature, attendu):
            return None
        payload = json.loads(_b64url_decode(payload_b64))
    except (ValueError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    sub = payload.get("sub")
    exp = payload.get("exp")
    if not isinstance(sub, str) or not isinstance(exp, (int, float)) or exp < time.time():
        return None
    attendus = identifiants_attendus()
    if attendus is not None and not hmac.compare_digest(
        sub.encode("utf-8"), attendus[0].encode("utf-8")
    ):
        return None
    return sub


def verifier_identifiants(username: str, password: str) -> bool:
    attendus = identifiants_attendus()
    if attendus is None:
        return False
    user_ok = hmac.compare_digest(str(username).encode("utf-8"), attendus[0].encode("utf-8"))
    pass_ok = hmac.compare_digest(str(password).encode("utf-8"), attendus[1].encode("utf-8"))
    return bool(user_ok and pass_ok)


def cookie_secure(scheme: str = "", forwarded_proto: str = "") -> bool:
    if scheme == "https":
        return True
    premier = str(forwarded_proto or "").split(",")[0].strip().lower()
    if premier == "https":
        return True
    valeur = str(_reglages().jobpilot_cookie_secure or "").strip().lower()
    return valeur in ("1", "true", "yes", "on")


def utilisateur_requete(cookies: dict[str, Any]) -> str | None:
    return verifier_token(cookies.get(COOKIE_SESSION))
