"""Persistance serveur des conversations, espace partagé unique.

Backend Turso (Hrana over HTTP) si TURSO_DATABASE_URL et TURSO_AUTH_TOKEN sont
définis, sinon repli sur une base SQLite locale.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from src.config import ROOT

REGEX_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
TAILLE_MAX_PAYLOAD = 5 * 1024 * 1024
TITRE_DEFAUT = "Nouvelle conversation"
CHEMIN_DB_DEFAUT = ROOT / "out" / "ui_state" / "jobpilot.db"

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS jobpilot_conversations ("
    "id TEXT PRIMARY KEY, "
    "titre TEXT NOT NULL, "
    "payload TEXT NOT NULL, "
    "updated_at REAL NOT NULL)"
)
SQL_LISTER = (
    "SELECT id, titre, payload, updated_at FROM jobpilot_conversations "
    "ORDER BY updated_at DESC"
)
SQL_LIRE = (
    "SELECT id, titre, payload, updated_at FROM jobpilot_conversations WHERE id = ?"
)
SQL_UPSERT = (
    "INSERT INTO jobpilot_conversations (id, titre, payload, updated_at) "
    "VALUES (?, ?, ?, CAST(? AS REAL)) "
    "ON CONFLICT(id) DO UPDATE SET "
    "titre=excluded.titre, payload=excluded.payload, updated_at=excluded.updated_at"
)
SQL_SUPPRIMER = "DELETE FROM jobpilot_conversations WHERE id = ?"


class PersistanceIndisponible(RuntimeError):
    """Backend de persistance injoignable, en erreur ou réponse invalide."""


class PayloadTropGrand(ValueError):
    """Payload de conversation au-delà de la limite autorisée."""


def valider_id(conv_id: Any) -> str:
    if not isinstance(conv_id, str) or not REGEX_ID.fullmatch(conv_id):
        raise ValueError(
            "Identifiant de conversation invalide (1 à 80 caractères alphanumériques, _ ou -)."
        )
    return conv_id


def normaliser_url_turso(url: str) -> str:
    base = str(url or "").strip()
    for prefixe in ("libsql://", "turso://"):
        if base.startswith(prefixe):
            base = "https://" + base[len(prefixe):]
            break
    base = base.rstrip("/")
    if not base.endswith("/v2/pipeline"):
        base += "/v2/pipeline"
    return base


def _preparer_payload(
    conv_id: str, conversation: Any, metas: Any
) -> tuple[str, str]:
    if not isinstance(conversation, dict):
        raise ValueError("conversation doit être un objet JSON")  # noqa: TRY004 - mappé en HTTP 400
    if conversation.get("id") != conv_id:
        raise ValueError("conversation.id ne correspond pas à l'identifiant")
    if not isinstance(conversation.get("messages"), list):
        raise ValueError("conversation.messages doit être une liste")  # noqa: TRY004 - mappé en HTTP 400
    titre_brut = conversation.get("titre")
    if titre_brut is None:
        titre = TITRE_DEFAUT
    elif isinstance(titre_brut, str):
        titre = titre_brut.strip() or TITRE_DEFAUT
    else:
        raise ValueError("conversation.titre doit être une chaîne")
    if metas is None:
        metas = {}
    if not isinstance(metas, dict):
        raise ValueError("metas doit être un objet JSON")  # noqa: TRY004 - mappé en HTTP 400
    try:
        texte = json.dumps({"conversation": conversation, "metas": metas}, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"payload non sérialisable en JSON ({type(exc).__name__})") from None
    if len(texte.encode("utf-8")) > TAILLE_MAX_PAYLOAD:
        raise PayloadTropGrand(
            f"Conversation trop volumineuse ({TAILLE_MAX_PAYLOAD // (1024 * 1024)} Mo maximum)."
        )
    return titre, texte


def _ligne_vers_item(ligne: dict[str, Any]) -> dict[str, Any]:
    payload_brut = ligne.get("payload")
    try:
        payload = json.loads(payload_brut) if isinstance(payload_brut, str) else {}
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    conversation = payload.get("conversation")
    metas = payload.get("metas")
    if not isinstance(conversation, dict):
        conversation = {}
    if not isinstance(metas, dict):
        metas = {}
    try:
        updated_at = float(ligne.get("updated_at") or 0.0)
    except (TypeError, ValueError):
        updated_at = 0.0
    return {
        "id": str(ligne.get("id", "")),
        "titre": str(ligne.get("titre", TITRE_DEFAUT)),
        "updated_at": updated_at,
        "conversation": conversation,
        "metas": metas,
    }


def _post_pipeline(
    url: str,
    token: str,
    requetes: list[dict[str, Any]],
    *,
    transport: httpx.BaseTransport | None = None,
    timeout: float = 8.0,
) -> list[dict[str, Any]]:
    """POST Hrana v2 /v2/pipeline. Ne laisse jamais fuiter le token."""
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            reponse = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={"requests": requetes},
            )
    except Exception as exc:  # noqa: BLE001 - toute erreur réseau devient 503
        raise PersistanceIndisponible(
            f"Service de persistance injoignable ({type(exc).__name__})"
        ) from None
    if reponse.status_code >= 400:
        raise PersistanceIndisponible(
            f"Service de persistance en erreur (HTTP {reponse.status_code})"
        )
    try:
        donnees = reponse.json()
    except Exception as exc:  # noqa: BLE001 - réponse non JSON
        raise PersistanceIndisponible(
            f"Réponse de persistance illisible ({type(exc).__name__})"
        ) from None
    results = donnees.get("results") if isinstance(donnees, dict) else None
    if not isinstance(results, list) or not results:
        raise PersistanceIndisponible("Réponse de persistance invalide")
    return results


def _valeur_cellule(cellule: Any) -> Any:
    if not isinstance(cellule, dict):
        raise PersistanceIndisponible("Cellule de persistance invalide")
    type_cellule = cellule.get("type")
    if type_cellule == "null":
        return None
    valeur = cellule.get("value")
    if type_cellule == "integer":
        try:
            return int(valeur)
        except (TypeError, ValueError):
            raise PersistanceIndisponible("Valeur entière de persistance invalide") from None
    if type_cellule == "float":
        try:
            return float(valeur)
        except (TypeError, ValueError):
            raise PersistanceIndisponible("Valeur réelle de persistance invalide") from None
    if type_cellule == "text":
        return "" if valeur is None else str(valeur)
    return valeur


def _parser_execution(results: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    try:
        premier = results[0]
        if not isinstance(premier, dict) or premier.get("type") != "ok":
            raise PersistanceIndisponible("Exécution de persistance en échec")
        response = premier.get("response")
        resultat = response.get("result") if isinstance(response, dict) else None
        if not isinstance(resultat, dict):
            raise PersistanceIndisponible("Réponse de persistance invalide")
        cols = resultat.get("cols") or []
        noms = [col.get("name") if isinstance(col, dict) else None for col in cols]
        lignes_brutes = resultat.get("rows") or []
        if not isinstance(lignes_brutes, list):
            raise PersistanceIndisponible("Réponse de persistance invalide")
        lignes: list[dict[str, Any]] = []
        for ligne in lignes_brutes:
            if not isinstance(ligne, list):
                raise PersistanceIndisponible("Ligne de persistance invalide")
            lignes.append(
                {
                    noms[i]: _valeur_cellule(cell)
                    for i, cell in enumerate(ligne)
                    if i < len(noms)
                }
            )
        try:
            affectees = int(resultat.get("affected_row_count", 0) or 0)
        except (TypeError, ValueError):
            affectees = 0
        return lignes, affectees
    except PersistanceIndisponible:
        raise
    except Exception as exc:  # noqa: BLE001 - format inattendu
        raise PersistanceIndisponible(
            f"Réponse de persistance invalide ({type(exc).__name__})"
        ) from None


class Magasin:
    """Magasin de conversations unique (espace partagé, sans user_id)."""

    def __init__(
        self,
        *,
        turso_database_url: str = "",
        turso_auth_token: str = "",
        chemin_local: str | Path | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 8.0,
    ) -> None:
        url = str(turso_database_url or "").strip()
        token = str(turso_auth_token or "").strip()
        self._turso = bool(url and token)
        self._url = normaliser_url_turso(url) if self._turso else ""
        self._token = token if self._turso else ""
        self._chemin = (
            Path(chemin_local).expanduser()
            if chemin_local
            else CHEMIN_DB_DEFAUT
        )
        self._transport = transport
        self._timeout = timeout
        self._verrou = threading.Lock()
        self._table_prete = False

    def backend(self) -> str:
        return "turso" if self._turso else "local"

    def mode(self) -> str:
        return self.backend()

    def persistant(self) -> bool:
        return self._turso

    def _executer(self, sql: str, args: tuple[str, ...] = ()) -> tuple[list[dict[str, Any]], int]:
        if self._turso:
            return self._executer_turso(sql, args)
        return self._executer_local(sql, args)

    def _executer_local(
        self, sql: str, args: tuple[str, ...]
    ) -> tuple[list[dict[str, Any]], int]:
        try:
            self._chemin.parent.mkdir(parents=True, exist_ok=True)
            connexion = sqlite3.connect(self._chemin, timeout=10.0)
            try:
                curseur = connexion.execute(sql, args)
                lignes: list[dict[str, Any]] = []
                if curseur.description:
                    noms = [description[0] for description in curseur.description]
                    lignes = [dict(zip(noms, ligne)) for ligne in curseur.fetchall()]
                affectees = curseur.rowcount
                connexion.commit()
                return lignes, affectees
            finally:
                connexion.close()
        except (sqlite3.Error, OSError) as exc:
            raise PersistanceIndisponible(
                f"Base locale indisponible ({type(exc).__name__})"
            ) from None

    def _executer_turso(
        self, sql: str, args: tuple[str, ...]
    ) -> tuple[list[dict[str, Any]], int]:
        requetes = [
            {
                "type": "execute",
                "stmt": {
                    "sql": sql,
                    "args": [{"type": "text", "value": str(arg)} for arg in args],
                    "named_args": [],
                },
            },
            {"type": "close"},
        ]
        results = _post_pipeline(
            self._url,
            self._token,
            requetes,
            transport=self._transport,
            timeout=self._timeout,
        )
        return _parser_execution(results)

    def _assurer_table(self) -> None:
        if self._table_prete:
            return
        with self._verrou:
            if self._table_prete:
                return
            self._executer(SCHEMA)
            self._table_prete = True

    def lister(self) -> list[dict[str, Any]]:
        self._assurer_table()
        lignes, _ = self._executer(SQL_LISTER)
        return [_ligne_vers_item(ligne) for ligne in lignes]

    def lire(self, conv_id: str) -> dict[str, Any] | None:
        valider_id(conv_id)
        self._assurer_table()
        lignes, _ = self._executer(SQL_LIRE, (conv_id,))
        return _ligne_vers_item(lignes[0]) if lignes else None

    def enregistrer(
        self, conv_id: str, conversation: dict[str, Any], metas: dict[str, Any] | None = None
    ) -> float:
        valider_id(conv_id)
        titre, payload = _preparer_payload(conv_id, conversation, metas)
        self._assurer_table()
        updated_at = time.time()
        self._executer(SQL_UPSERT, (conv_id, titre, payload, repr(updated_at)))
        return updated_at

    def supprimer(self, conv_id: str) -> bool:
        valider_id(conv_id)
        self._assurer_table()
        _, affectees = self._executer(SQL_SUPPRIMER, (conv_id,))
        return affectees > 0


_magasin: Magasin | None = None
_cle_magasin: tuple[str, str, str] | None = None
_verrou_magasin = threading.Lock()


def creer_magasin(
    *,
    turso_database_url: str = "",
    turso_auth_token: str = "",
    chemin_local: str | Path | None = None,
    transport: httpx.BaseTransport | None = None,
) -> Magasin:
    return Magasin(
        turso_database_url=turso_database_url,
        turso_auth_token=turso_auth_token,
        chemin_local=chemin_local,
        transport=transport,
    )


def obtenir_magasin() -> Magasin:
    """Instance par défaut, recréée si la configuration change (tests/env)."""
    global _magasin, _cle_magasin
    from src.config import Settings

    reglages = Settings()
    url = str(reglages.turso_database_url or "").strip()
    token = str(reglages.turso_auth_token or "").strip()
    chemin = str(reglages.jobpilot_db_path or "").strip()
    cle = (url, token, chemin)
    with _verrou_magasin:
        if _magasin is None or _cle_magasin != cle:
            _magasin = Magasin(
                turso_database_url=url,
                turso_auth_token=token,
                chemin_local=chemin or None,
            )
            _cle_magasin = cle
        return _magasin


def reinitialiser_magasin() -> None:
    """Vide le cache d'instance par défaut (utile pour les tests)."""
    global _magasin, _cle_magasin
    with _verrou_magasin:
        _magasin = None
        _cle_magasin = None
