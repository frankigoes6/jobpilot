from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from src.api import auth, persistance
from src.api.ressources import charger_ressources
from src.config import ROOT
from src.ui import etat as etat_mod
from src.ui.chat import executer_tour, infos_reponse
from src.ui.cv_upload import extraire_cv

RACINE_SORTIE = ROOT / "out" / "ui"
SUIVI_DEMO = ROOT / "data" / "suivi" / "suivi_demo.xlsx"
SUIVI_SANDBOX = ROOT / "out" / "ui" / "suivi.xlsx"
FRONTEND_DIST_DEFAUT = ROOT / "frontend" / "dist"
MAX_TAILLE_CV = 5 * 1024 * 1024
MARGE_MULTIPART = 64 * 1024
ROUTES_PUBLIQUES = {"/api/health", "/api/me", "/api/login", "/api/logout"}
_SUFFIXE_SUR = re.compile(r"\.[a-z0-9]{1,10}")


class ChatRequest(BaseModel):
    etat: dict[str, Any] | None = None
    question: str
    niveau: int = 2
    autoriser_excel: bool = False


class LoginRequest(BaseModel):
    username: str
    password: str


class ConversationEnregistree(BaseModel):
    conversation: dict[str, Any]
    metas: dict[str, Any] = Field(default_factory=dict)


def _erreur_lisible(exc: BaseException) -> str:
    from src.config import settings

    if not settings.has_llm:
        return (
            "clé API absente (OPENCODE_API_KEY). Renseignez .env puis relancez l'application."
        )
    texte = str(exc).replace("\n", " ").strip()
    return f"{type(exc).__name__} : {texte[:500]}" if texte else type(exc).__name__


def _normaliser_niveau(valeur: Any) -> int:
    try:
        niveau = int(valeur)
    except (TypeError, ValueError):
        return 2
    return niveau if niveau in (0, 1, 2, 3) else 2


def _sse(type_evenement: str, donnees: dict[str, Any]) -> str:
    return f"event: {type_evenement}\ndata: {json.dumps(donnees, ensure_ascii=False)}\n\n"


def _frontend_dist() -> Path:
    surcharge = os.getenv("JOBPILOT_FRONTEND_DIST", "").strip()
    return Path(surcharge).expanduser() if surcharge else FRONTEND_DIST_DEFAUT


def _flux_chat(requete: ChatRequest) -> Iterator[str]:
    try:
        etat_propre = etat_mod.normaliser_etat(requete.etat)
        conv_id = etat_mod.conversation_active(etat_propre)["id"]
        try:
            ressources = charger_ressources()
            erreur_chargement = ""
        except Exception as exc:  # noqa: BLE001 - affichée dans le chat
            ressources = None
            erreur_chargement = _erreur_lisible(exc)
        for maj in executer_tour(
            etat=etat_propre,
            question=requete.question,
            niveau=_normaliser_niveau(requete.niveau),
            autoriser_excel=bool(requete.autoriser_excel),
            ressources=ressources,
            erreur_chargement=erreur_chargement,
            racine_sortie=RACINE_SORTIE,
            avec_footer=False,
        ):
            if not maj.get("termine"):
                evenement = maj.get("evenement")
                if not isinstance(evenement, dict):
                    continue
                type_ev = evenement.get("type")
                if type_ev == "token":
                    yield _sse("token", {"texte": str(evenement.get("texte", ""))})
                elif type_ev == "statut":
                    yield _sse("statut", {"texte": str(evenement.get("texte", ""))})
                elif type_ev == "outil":
                    donnees: dict[str, Any] = {
                        "nom": str(evenement.get("nom", "")),
                        "statut": str(evenement.get("statut", "")),
                        "resume": str(evenement.get("resume", "") or ""),
                    }
                    if "arguments" in evenement:
                        donnees["arguments"] = evenement.get("arguments")
                    yield _sse("outil", donnees)
                continue
            footer = str(maj.get("footer", "") or "")
            erreur = str(maj.get("erreur", "") or "")
            meta = infos_reponse(
                maj.get("reponse_finale"),
                footer,
                maj.get("fichiers_modifies") or [],
                erreur,
                conv_id=conv_id,
            )
            yield _sse(
                "fin",
                {
                    "etat": maj["etat"],
                    "conv_id": conv_id,
                    "message": str(maj.get("message_final", "") or ""),
                    "footer": footer,
                    "meta": meta,
                    "erreur": erreur,
                },
            )
    except Exception as exc:  # noqa: BLE001 - le flux SSE ne doit pas crasher le serveur
        yield _sse("erreur", {"message": _erreur_lisible(exc)})


def create_app() -> FastAPI:
    app = FastAPI(title="JobPilot API", docs_url="/api/docs", openapi_url="/api/openapi.json")

    @app.middleware("http")
    async def garde_auth(request: Request, call_next: Any) -> Any:
        chemin = request.url.path
        if chemin.startswith("/api/"):
            try:
                requise = auth.auth_requise()
            except auth.ConfigurationAuthIncomplete as exc:
                if chemin != "/api/health":
                    return JSONResponse({"detail": str(exc)}, status_code=503)
                requise = False
            if (
                requise
                and chemin not in ROUTES_PUBLIQUES
                and auth.utilisateur_requete(request.cookies) is None
            ):
                return JSONResponse({"detail": "Authentification requise"}, status_code=401)
            if chemin == "/api/cv/extract" and request.method == "POST":
                entete = request.headers.get("content-length")
                try:
                    taille = int(entete) if entete is not None else 0
                except ValueError:
                    taille = 0
                if taille > MAX_TAILLE_CV + MARGE_MULTIPART:
                    detail = (
                        f"Fichier trop volumineux "
                        f"({MAX_TAILLE_CV // (1024 * 1024)} Mo maximum)."
                    )
                    return JSONResponse({"detail": detail}, status_code=413)
        return await call_next(request)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/me")
    def me(request: Request) -> dict[str, Any]:
        if not auth.auth_requise():
            return {"auth_required": False, "authenticated": True, "user": None}
        user = auth.utilisateur_requete(request.cookies)
        return {"auth_required": True, "authenticated": user is not None, "user": user}

    @app.post("/api/login")
    def login(identifiants: LoginRequest, request: Request) -> JSONResponse:
        if not auth.auth_requise():
            return JSONResponse({"authenticated": True, "user": identifiants.username})
        if not auth.verifier_identifiants(identifiants.username, identifiants.password):
            raise HTTPException(status_code=401, detail="Identifiants invalides")
        user = identifiants.username.strip()
        reponse = JSONResponse({"authenticated": True, "user": user})
        reponse.set_cookie(
            key=auth.COOKIE_SESSION,
            value=auth.creer_token(user),
            max_age=auth.DUREE_SESSION_S,
            httponly=True,
            samesite="lax",
            secure=auth.cookie_secure(
                request.url.scheme, request.headers.get("x-forwarded-proto", "")
            ),
            path="/",
        )
        return reponse

    @app.post("/api/logout")
    def logout(request: Request) -> JSONResponse:
        reponse = JSONResponse({"ok": True})
        reponse.delete_cookie(
            key=auth.COOKIE_SESSION,
            path="/",
            httponly=True,
            samesite="lax",
            secure=auth.cookie_secure(
                request.url.scheme, request.headers.get("x-forwarded-proto", "")
            ),
        )
        return reponse

    @app.post("/api/cv/extract")
    async def extraire_cv_api(file: Annotated[UploadFile, File()]) -> dict[str, str]:
        nom_brut = (file.filename or "cv").strip() or "cv"
        nom = Path(nom_brut.replace("\\", "/")).name.strip() or "cv"
        contenu = await file.read(MAX_TAILLE_CV + 1)
        if len(contenu) > MAX_TAILLE_CV:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"fichier trop volumineux "
                    f"({MAX_TAILLE_CV // (1024 * 1024)} Mo maximum)"
                ),
            )
        suffixe = Path(nom).suffix.lower()
        if not _SUFFIXE_SUR.fullmatch(suffixe):
            suffixe = ""
        try:
            with tempfile.TemporaryDirectory() as dossier:
                chemin = Path(dossier) / f"cv{suffixe}"
                chemin.write_bytes(contenu)
                markdown = extraire_cv(chemin)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"nom": nom, "markdown": markdown}

    @app.post("/api/suivi/reset")
    def reset_suivi() -> dict[str, bool]:
        sandbox = Path(SUIVI_SANDBOX)
        temporaire: Path | None = None
        try:
            sandbox.parent.mkdir(parents=True, exist_ok=True)
            fd, nom_tmp = tempfile.mkstemp(
                prefix=".suivi-", suffix=".tmp", dir=sandbox.parent
            )
            os.close(fd)
            temporaire = Path(nom_tmp)
            shutil.copyfile(SUIVI_DEMO, temporaire)
            os.replace(temporaire, sandbox)
            temporaire = None
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"réinitialisation impossible : {type(exc).__name__}",
            ) from exc
        finally:
            if temporaire is not None:
                try:
                    temporaire.unlink(missing_ok=True)
                except OSError:
                    pass
        return {"ok": True}

    @app.get("/api/artefacts/{conv_id}/{chemin:path}")
    def artefact(conv_id: str, chemin: str) -> FileResponse:
        introuvable = HTTPException(status_code=404, detail="Artefact introuvable")
        racine_conversations = (Path(RACINE_SORTIE) / "conversations").resolve()
        if (
            not conv_id
            or "/" in conv_id
            or "\\" in conv_id
            or ".." in conv_id
        ):
            raise introuvable
        dossier = (racine_conversations / conv_id).resolve()
        if not dossier.is_relative_to(racine_conversations) or dossier == racine_conversations:
            raise introuvable
        if (
            not chemin
            or chemin.startswith(("/", "\\"))
            or "\\" in chemin
            or Path(chemin).is_absolute()
            or ".." in Path(chemin).parts
        ):
            raise introuvable
        candidat = (dossier / chemin).resolve()
        if not candidat.is_relative_to(dossier) or not candidat.is_file():
            raise introuvable
        return FileResponse(candidat, filename=candidat.name)

    @app.get("/api/conversations")
    def lister_conversations() -> dict[str, Any]:
        magasin = persistance.obtenir_magasin()
        try:
            conversations = magasin.lister()
        except persistance.PersistanceIndisponible as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {
            "backend": magasin.backend(),
            "persistant": magasin.persistant(),
            "conversations": conversations,
        }

    @app.put("/api/conversations/{conv_id}")
    def enregistrer_conversation(
        conv_id: str, corps: ConversationEnregistree
    ) -> dict[str, Any]:
        magasin = persistance.obtenir_magasin()
        try:
            updated_at = magasin.enregistrer(conv_id, corps.conversation, corps.metas)
        except persistance.PayloadTropGrand as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except persistance.PersistanceIndisponible as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"ok": True, "id": conv_id, "updated_at": updated_at}

    @app.delete("/api/conversations/{conv_id}")
    def supprimer_conversation(conv_id: str) -> dict[str, bool]:
        magasin = persistance.obtenir_magasin()
        try:
            magasin.supprimer(conv_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except persistance.PersistanceIndisponible as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"ok": True}

    @app.post("/api/chat")
    def chat(requete: ChatRequest) -> StreamingResponse:
        return StreamingResponse(
            _flux_chat(requete),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    @app.get("/{full_path:path}")
    def frontend(full_path: str) -> Any:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        dist = _frontend_dist()
        index = dist / "index.html"
        if not index.is_file():
            return JSONResponse(
                status_code=404,
                content={
                    "detail": (
                        "Frontend non construit. Lancez : "
                        "cd frontend && npm ci && npm run build"
                    )
                },
            )
        if full_path:
            try:
                candidat = (dist / full_path).resolve()
                if candidat.is_relative_to(dist.resolve()) and candidat.is_file():
                    return FileResponse(candidat)
            except OSError:
                pass
            if full_path.startswith("assets/"):
                raise HTTPException(status_code=404, detail="Not Found")
        return FileResponse(index)

    return app


app = create_app()


def main() -> None:
    import uvicorn

    try:
        port = int(os.getenv("PORT", "8000").strip() or "8000")
    except ValueError:
        port = 8000
    uvicorn.run("src.api.server:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
