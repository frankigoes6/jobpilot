from __future__ import annotations

import json
import re
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from src.api import auth, server
from src.config import ROOT
from src.levels import streaming
from src.schemas import Citation, CVProfil, Offre, ReponseRAG
from src.ui import etat as E
from src.ui.chat import executer_tour, infos_reponse


@pytest.fixture(autouse=True)
def _env_isole(monkeypatch: pytest.MonkeyPatch) -> None:
    for nom in (
        "JOBPILOT_UI_USER",
        "JOBPILOT_UI_PASSWORD",
        "JOBPILOT_SESSION_SECRET",
        "JOBPILOT_COOKIE_SECURE",
        "JOBPILOT_FRONTEND_DIST",
    ):
        monkeypatch.delenv(nom, raising=False)


class FakeRessources:
    def __init__(self) -> None:
        self.offres = {
            "O001": Offre(
                id="O001",
                source="jooble",
                source_id="src-1",
                titre="Data Analyst",
                entreprise="Acme",
                ville="Paris",
                contrat="Alternance",
                description="Python SQL data",
            )
        }
        self.passages: list[Any] = []
        self.profil = CVProfil(nom="Test")
        self.client = object()
        self.dense = object()
        self.retriever_base = SimpleNamespace(nom="base")
        self.cv_demandes: list[str] = []

    def retriever_pour_cv(self, markdown: str) -> Any:
        self.cv_demandes.append(markdown)
        return SimpleNamespace(nom="cv")


def _reponse(niveau: int = 2) -> ReponseRAG:
    return ReponseRAG(
        demande="q",
        niveau=niveau,
        reponse="Bonjour",
        passages=["O001§1"],
        citations=[Citation(passage_id="O001§1", extrait="extrait source")],
        outils_appeles=["rechercher_offres"],
        artefacts=["lettre"],
        modele="modele-test",
        tokens_in=12,
        tokens_out=34,
        cout_usd=0.0012,
        latence_s=1.5,
    )


def _parser_sse(texte: str) -> list[tuple[str, dict[str, Any]]]:
    evenements: list[tuple[str, dict[str, Any]]] = []
    for bloc in texte.split("\n\n"):
        if not bloc.strip():
            continue
        type_ev = ""
        donnees: dict[str, Any] = {}
        for ligne in bloc.splitlines():
            if ligne.startswith("event: "):
                type_ev = ligne[len("event: ") :]
            elif ligne.startswith("data: "):
                donnees = json.loads(ligne[len("data: ") :])
        evenements.append((type_ev, donnees))
    return evenements


def _faux_flux_complet(vus: dict[str, Any]):
    def faux_flux(niveau, client, question, *, ctx=None, retriever=None, historique=None, resume="", **kwargs):
        vus.update(
            niveau=niveau,
            question=question,
            ctx=ctx,
            retriever=retriever,
            historique=list(historique or []),
            resume=resume,
            inclure_suivi=kwargs.get("inclure_suivi"),
        )
        yield {"type": "statut", "texte": "Réflexion…"}
        yield {
            "type": "outil",
            "nom": "rechercher_offres",
            "arguments": {"requete": "data"},
            "statut": "debut",
            "resume": "rechercher_offres — data",
        }
        yield {
            "type": "outil",
            "nom": "rechercher_offres",
            "arguments": {"requete": "data"},
            "statut": "ok",
            "resume": "1 résultat(s) : O001",
        }
        yield {"type": "token", "texte": "Bon"}
        yield {"type": "token", "texte": "jour"}
        dossier = ctx.sortie_dir / "lettres"
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "O001_lettre.md").write_text("# Lettre", encoding="utf-8")
        yield {"type": "fin", "reponse": _reponse()}

    return faux_flux


def test_auth_obligatoire_cookie_et_logout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JOBPILOT_UI_USER", "alice")
    monkeypatch.setenv("JOBPILOT_UI_PASSWORD", "secret")
    client = TestClient(server.create_app())

    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/me").json() == {
        "auth_required": True,
        "authenticated": False,
        "user": None,
    }
    chat = client.post("/api/chat", json={"question": "Bonjour"})
    assert chat.status_code == 401
    assert chat.json() == {"detail": "Authentification requise"}
    assert client.get("/api/artefacts/c_x/lettres/a.md").status_code == 401
    cv = client.post(
        "/api/cv/extract",
        files={"file": ("cv.txt", b"Data analyst Python SQL " * 3, "text/plain")},
    )
    assert cv.status_code == 401
    assert cv.json() == {"detail": "Authentification requise"}

    mauvais = client.post("/api/login", json={"username": "alice", "password": "faux"})
    assert mauvais.status_code == 401
    assert mauvais.json() == {"detail": "Identifiants invalides"}
    mauvaise_cle = client.post("/api/login", json={"username": "bob", "password": "secret"})
    assert mauvaise_cle.status_code == 401

    bon = client.post("/api/login", json={"username": "alice", "password": "secret"})
    assert bon.status_code == 200
    assert bon.json() == {"authenticated": True, "user": "alice"}
    entete = bon.headers.get("set-cookie", "").lower()
    assert "jobpilot_session=" in entete
    assert "httponly" in entete
    assert "samesite=lax" in entete
    assert client.get("/api/me").json() == {
        "auth_required": True,
        "authenticated": True,
        "user": "alice",
    }

    assert client.post("/api/logout").status_code == 200
    apres = client.get("/api/me").json()
    assert apres["authenticated"] is False
    assert apres["user"] is None


def test_api_ouverte_sans_env() -> None:
    client = TestClient(server.create_app())
    assert client.get("/api/me").json() == {
        "auth_required": False,
        "authenticated": True,
        "user": None,
    }
    cv = client.post(
        "/api/cv/extract",
        files={"file": ("cv.txt", b"Data analyst Python SQL " * 3, "text/plain")},
    )
    assert cv.status_code == 200
    assert client.get("/api/artefacts/inexistant/x.md").status_code == 404


def test_chat_sse_flux_complet_et_meta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "RACINE_SORTIE", tmp_path)
    ressources = FakeRessources()
    vus: dict[str, Any] = {}
    monkeypatch.setattr(server, "charger_ressources", lambda: ressources)
    monkeypatch.setattr(streaming, "repondre_en_flux", _faux_flux_complet(vus))

    client = TestClient(server.create_app())
    question = "Trouve-moi des offres data à Paris"
    reponse = client.post(
        "/api/chat",
        json={"etat": None, "question": question, "niveau": 2},
    )
    assert reponse.status_code == 200
    assert reponse.headers["content-type"].startswith("text/event-stream")
    assert reponse.headers["cache-control"] == "no-cache"
    assert reponse.headers["x-accel-buffering"] == "no"

    evenements = _parser_sse(reponse.text)
    assert [t for t, _ in evenements] == [
        "statut",
        "outil",
        "outil",
        "token",
        "token",
        "fin",
    ]
    assert evenements[0][1] == {"texte": "Réflexion…"}
    assert evenements[1][1]["nom"] == "rechercher_offres"
    assert evenements[1][1]["statut"] == "debut"
    assert evenements[1][1]["arguments"] == {"requete": "data"}
    assert evenements[2][1]["statut"] == "ok"
    assert "".join(d["texte"] for t, d in evenements if t == "token") == "Bonjour"

    fin = evenements[-1][1]
    conv_id = fin["conv_id"]
    assert conv_id.startswith("c_")
    assert fin["message"] == "Bonjour"
    assert "---" not in fin["message"]
    assert "**Sources**" not in fin["message"]
    assert "**Sources** : [O001§1] extrait source" in fin["footer"]
    assert "**Outils** : rechercher_offres" in fin["footer"]
    assert "**Artefacts** : lettre" in fin["footer"]
    assert "O001_lettre.md" in fin["footer"]
    assert "**Coût** : 12 tokens in / 34 tokens out" in fin["footer"]
    assert fin["erreur"] == ""

    meta = fin["meta"]
    assert meta["sources"] == [{"id": "O001§1", "extrait": "extrait source"}]
    assert meta["outils"] == ["rechercher_offres"]
    assert meta["artefacts"] == ["lettre"]
    assert meta["fichiers"] == [
        {
            "chemin": "lettres/O001_lettre.md",
            "nom": "O001_lettre.md",
            "url": f"/api/artefacts/{conv_id}/lettres/O001_lettre.md",
        }
    ]
    assert meta["tokens_in"] == 12
    assert meta["tokens_out"] == 34
    assert meta["cout_usd"] == pytest.approx(0.0012)
    assert meta["latence_s"] == pytest.approx(1.5)
    assert meta["modele"] == "modele-test"
    assert meta["niveau"] == 2
    assert meta["abstention"] is False
    assert meta["confirmation_demandee"] is False
    assert meta["erreur"] == ""

    etat = fin["etat"]
    assert etat["active_id"] == conv_id
    conv = etat["conversations"][conv_id]
    assert conv["titre"] == E.titre_depuis_texte(question)
    assert conv["messages"][-1] == {"role": "assistant", "content": "Bonjour"}
    assert conv["messages"][-2] == {"role": "user", "content": question}
    assert conv["memoire"][-1] == {"role": "assistant", "content": "Bonjour"}
    assert conv["memoire"][-2] == {"role": "user", "content": question}

    assert vus["niveau"] == 2
    assert vus["question"] == question
    assert vus["inclure_suivi"] is False
    assert vus["ctx"].suivi_path == tmp_path / "suivi.xlsx"
    assert vus["ctx"].confirmer("mettre_a_jour_suivi") is False
    assert vus["ctx"].sortie_dir == tmp_path / "conversations" / conv_id
    assert vus["retriever"] is ressources.retriever_base


def test_chat_sse_cv_personnalise_transmis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "RACINE_SORTIE", tmp_path)
    ressources = FakeRessources()
    vus: dict[str, Any] = {}

    def faux_flux(niveau, client, question, *, ctx=None, retriever=None, **kwargs):
        vus["ctx"] = ctx
        vus["retriever"] = retriever
        yield {"type": "fin", "reponse": _reponse()}

    monkeypatch.setattr(server, "charger_ressources", lambda: ressources)
    monkeypatch.setattr(streaming, "repondre_en_flux", faux_flux)

    etat = E.normaliser_etat(None)
    markdown = "# CV\n\n## CV\n\nData analyst Python SQL"
    etat = E.attacher_cv(etat, "cv_custom.txt", markdown)

    client = TestClient(server.create_app())
    reponse = client.post("/api/chat", json={"etat": etat, "question": "Question", "niveau": 2})
    assert reponse.status_code == 200
    evenements = _parser_sse(reponse.text)
    assert evenements[-1][0] == "fin"
    assert ressources.cv_demandes
    assert "Data analyst Python SQL" in ressources.cv_demandes[0]
    assert vus["ctx"].cv_markdown is not None
    assert "Data analyst Python SQL" in vus["ctx"].cv_markdown
    assert vus["ctx"].cv_source == "CV importé : cv_custom.txt"
    assert vus["retriever"].nom == "cv"


def test_chat_sse_erreur_flux_et_exception_inattendue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "RACINE_SORTIE", tmp_path)
    monkeypatch.setattr(server, "charger_ressources", lambda: FakeRessources())

    def faux_flux_en_panne(*args, **kwargs):
        yield {"type": "token", "texte": "Début"}
        raise RuntimeError("panne réseau simulée")

    monkeypatch.setattr(streaming, "repondre_en_flux", faux_flux_en_panne)
    client = TestClient(server.create_app())
    reponse = client.post("/api/chat", json={"question": "Question", "niveau": 2})
    assert reponse.status_code == 200
    evenements = _parser_sse(reponse.text)
    assert [t for t, _ in evenements] == ["token", "fin"]
    fin = evenements[-1][1]
    assert fin["erreur"] == "RuntimeError : panne réseau simulée"
    assert fin["footer"] == ""
    assert fin["message"] == "Début\n\n⚠️ Erreur : RuntimeError : panne réseau simulée"
    assert fin["meta"]["erreur"] == "RuntimeError : panne réseau simulée"
    assert fin["meta"]["tokens_in"] == 0
    assert fin["meta"]["sources"] == []

    def explosion(*args, **kwargs):
        raise RuntimeError("boom inattendu")

    monkeypatch.setattr(server, "executer_tour", explosion)
    monkeypatch.setattr(server, "_erreur_lisible", lambda exc: str(exc))
    reponse2 = client.post("/api/chat", json={"question": "Question", "niveau": 2})
    assert reponse2.status_code == 200
    evenements2 = _parser_sse(reponse2.text)
    assert [t for t, _ in evenements2] == ["erreur"]
    assert evenements2[0][1] == {"message": "boom inattendu"}


def test_cv_extract_valide_refuse_et_taille(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dossiers_crees: list[Path] = []
    vrai_temporary_directory = tempfile.TemporaryDirectory

    class TemporaryDirectorySuivi:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self._ctx = vrai_temporary_directory(*args, **kwargs)

        def __enter__(self) -> str:
            chemin = self._ctx.__enter__()
            dossiers_crees.append(Path(chemin))
            return chemin

        def __exit__(self, *exc: object) -> Any:
            return self._ctx.__exit__(*exc)

    monkeypatch.setattr(server.tempfile, "TemporaryDirectory", TemporaryDirectorySuivi)
    client = TestClient(server.create_app())

    contenu = "# Jean Dupont\n\nData analyst Python SQL, 5 ans d'expérience.".encode()
    valide = client.post(
        "/api/cv/extract", files={"file": ("cv.txt", contenu, "text/plain")}
    )
    assert valide.status_code == 200
    donnees = valide.json()
    assert donnees["nom"] == "cv.txt"
    assert isinstance(donnees["markdown"], str)
    assert "Jean Dupont" in donnees["markdown"]
    assert dossiers_crees and not dossiers_crees[0].exists()
    assert not (ROOT / "cv.txt").exists()

    refuse = client.post(
        "/api/cv/extract", files={"file": ("cv.exe", contenu, "application/octet-stream")}
    )
    assert refuse.status_code == 400
    assert refuse.json()["detail"]

    monkeypatch.setattr(server, "MAX_TAILLE_CV", 64)
    trop_gros = client.post(
        "/api/cv/extract", files={"file": ("cv.txt", b"x" * 200, "text/plain")}
    )
    assert trop_gros.status_code == 400
    assert "volumineux" in trop_gros.json()["detail"]


def test_artefacts_telechargement_et_traversee(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "RACINE_SORTIE", tmp_path)
    dossier = tmp_path / "conversations" / "c_test" / "lettres"
    dossier.mkdir(parents=True)
    (dossier / "O001_lettre.md").write_text("# Lettre", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("SECRET", encoding="utf-8")
    (tmp_path / "conversations" / "secret2.txt").write_text("SECRET2", encoding="utf-8")

    client = TestClient(server.create_app())
    ok = client.get("/api/artefacts/c_test/lettres/O001_lettre.md")
    assert ok.status_code == 200
    assert ok.text == "# Lettre"
    assert "O001_lettre.md" in ok.headers.get("content-disposition", "")

    for url in (
        "/api/artefacts/c_test/%2e%2e/secret.txt",
        "/api/artefacts/c_test/..%5c..%5csecret.txt",
        "/api/artefacts/c_test/lettres/%2e%2e%2f%2e%2e%2fsecret.txt",
        "/api/artefacts/%2e%2e/secret.txt",
        "/api/artefacts/c_test/%2fetc%2fpasswd",
        "/api/artefacts/c_test/..%5csecret.txt",
        "/api/artefacts/c_test/lettres/inexistant.md",
    ):
        refus = client.get(url)
        assert refus.status_code in (400, 404), url
        assert "SECRET" not in refus.text


def test_route_reset_suivi_retiree() -> None:
    application = server.create_app()
    chemins = {getattr(route, "path", "") for route in application.routes}
    assert "/api/suivi/reset" not in chemins
    client = TestClient(application)
    reponse = client.post("/api/suivi/reset")
    assert reponse.status_code in (404, 405)
    assert not hasattr(server, "SUIVI_DEMO")
    assert not hasattr(server, "SUIVI_SANDBOX")


def test_frontend_statique_et_fallback_spa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    index = "<html><body>JobPilot</body></html>"
    (dist / "index.html").write_text(index, encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    monkeypatch.setenv("JOBPILOT_FRONTEND_DIST", str(dist))

    client = TestClient(server.create_app())
    assert client.get("/").text == index
    assert client.get("/conversations/abc").text == index
    assert client.get("/assets/app.js").text == "console.log('ok')"
    sante = client.get("/api/health")
    assert sante.status_code == 200
    assert sante.json() == {"status": "ok"}
    assert client.get("/api/inconnu").status_code == 404

    monkeypatch.setenv("JOBPILOT_FRONTEND_DIST", str(tmp_path / "absent"))
    client2 = TestClient(server.create_app())
    absent = client2.get("/")
    assert absent.status_code == 404
    assert "frontend" in absent.json()["detail"].lower()


def test_executer_tour_sans_footer_expose_evenements_et_meta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vus: dict[str, Any] = {}
    monkeypatch.setattr(streaming, "repondre_en_flux", _faux_flux_complet(vus))
    mises_a_jour = list(
        executer_tour(
            etat=E.normaliser_etat(None),
            question="Question",
            niveau=2,
            ressources=FakeRessources(),
            racine_sortie=tmp_path,
            avec_footer=False,
        )
    )
    intermediaires = [m for m in mises_a_jour if not m["termine"]]
    evenements = [m["evenement"] for m in intermediaires if "evenement" in m]
    assert [e["type"] for e in evenements] == [
        "statut",
        "outil",
        "outil",
        "token",
        "token",
    ]
    assert evenements[1]["nom"] == "rechercher_offres"
    assert evenements[3]["texte"] == "Bon"
    for maj in intermediaires:
        for cle in ("etat", "conv_id", "messages", "activite", "termine"):
            assert cle in maj

    assert vus["inclure_suivi"] is False

    final = mises_a_jour[-1]
    assert final["termine"] is True
    assert final["message_final"] == "Bonjour"
    assert "---" not in final["message_final"]
    assert "**Sources**" not in final["message_final"]
    assert final["footer"].startswith("---")
    assert "**Sources** : [O001§1] extrait source" in final["footer"]
    assert final["erreur"] == ""
    assert final["fichiers_modifies"] == ["lettres/O001_lettre.md"]
    assert final["reponse_finale"] is not None
    conv = E.conversation_active(final["etat"])
    assert conv["messages"][-1]["content"] == "Bonjour"
    assert conv["memoire"][-1] == {"role": "assistant", "content": "Bonjour"}

    meta = infos_reponse(
        final["reponse_finale"],
        final["footer"],
        final["fichiers_modifies"],
        final["erreur"],
        conv_id=final["conv_id"],
    )
    assert meta["fichiers"] == [
        {
            "chemin": "lettres/O001_lettre.md",
            "nom": "O001_lettre.md",
            "url": f"/api/artefacts/{final['conv_id']}/lettres/O001_lettre.md",
        }
    ]


def test_infos_reponse_fallback_passages_et_none() -> None:
    reponse = ReponseRAG(demande="q", niveau=1, reponse="ok", passages=["O001§1"])
    meta = infos_reponse(reponse, "", [], "")
    assert meta["sources"] == [{"id": "O001§1", "extrait": ""}]
    assert meta["outils"] == []
    assert meta["artefacts"] == []
    assert meta["niveau"] == 1

    neutre = infos_reponse(None, "", ["lettres/a.md"], "boom", conv_id="c_1")
    assert neutre["sources"] == []
    assert neutre["tokens_in"] == 0
    assert neutre["tokens_out"] == 0
    assert neutre["cout_usd"] == 0.0
    assert neutre["latence_s"] == 0.0
    assert neutre["modele"] == ""
    assert neutre["niveau"] == 0
    assert neutre["abstention"] is False
    assert neutre["confirmation_demandee"] is False
    assert neutre["erreur"] == "boom"
    assert neutre["fichiers"] == [
        {
            "chemin": "lettres/a.md",
            "nom": "a.md",
            "url": "/api/artefacts/c_1/lettres/a.md",
        }
    ]


def test_render_yaml_valide_et_sans_secret_en_clair() -> None:
    data = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))
    service = data["services"][0]
    assert service["name"] == "jobpilot"
    assert service["plan"] == "free"
    assert service["healthCheckPath"] == "/api/health"
    assert service["runtime"] == "python"
    cles = {entree["key"]: entree for entree in service["envVars"]}
    assert cles["PYTHON_VERSION"]["value"] == "3.12.8"
    assert cles["NODE_VERSION"]["value"]
    assert cles["OPENCODE_API_KEY"]["sync"] is False
    assert cles["JOBPILOT_UI_USER"]["sync"] is False
    assert cles["JOBPILOT_UI_PASSWORD"]["sync"] is False
    assert cles["JOBPILOT_SESSION_SECRET"]["generateValue"] is True
    assert "value" not in cles["OPENCODE_API_KEY"]
    assert "value" not in cles["JOBPILOT_UI_PASSWORD"]


def test_ids_conversation_invalides_regeneres_et_artefacts_confines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "RACINE_SORTIE", tmp_path)
    ressources = FakeRessources()
    vus: dict[str, Any] = {}
    monkeypatch.setattr(server, "charger_ressources", lambda: ressources)
    monkeypatch.setattr(streaming, "repondre_en_flux", _faux_flux_complet(vus))

    etat_malveillant = {
        "conversations": {
            "../../evasion": {
                "id": "../../evasion",
                "titre": "Malveillante",
                "messages": [],
                "memoire": [],
                "resume": "",
                "cv": None,
            },
            "C:/Windows/Temp/evasion": {
                "id": "C:/Windows/Temp/evasion",
                "titre": "Absolue",
                "messages": [],
                "memoire": [],
                "resume": "",
                "cv": None,
            },
        },
        "active_id": "../../evasion",
        "compteur": 2,
    }
    client = TestClient(server.create_app())
    reponse = client.post(
        "/api/chat", json={"etat": etat_malveillant, "question": "Question", "niveau": 2}
    )
    assert reponse.status_code == 200
    evenements = _parser_sse(reponse.text)
    fin = evenements[-1][1]
    conv_id = fin["conv_id"]
    assert re.fullmatch(r"c_[0-9a-f]{12}", conv_id)

    etat_final = fin["etat"]
    assert etat_final["active_id"] == conv_id
    assert len(etat_final["conversations"]) == 2
    for identifiant in etat_final["conversations"]:
        assert re.fullmatch(r"c_[0-9a-f]{12}", identifiant)
    assert etat_final["conversations"][conv_id]["titre"] == "Question"
    assert "Absolue" in [
        conversation["titre"] for conversation in etat_final["conversations"].values()
    ]

    assert vus["ctx"].sortie_dir == tmp_path / "conversations" / conv_id
    fichiers = [chemin for chemin in tmp_path.rglob("*") if chemin.is_file()]
    assert fichiers == [
        tmp_path / "conversations" / conv_id / "lettres" / "O001_lettre.md"
    ]
    assert not (tmp_path.parent / "evasion").exists()
    assert not (tmp_path / "evasion").exists()
    assert not (tmp_path / "lettres").exists()

    from src.ui.chat import _dossier_conversation

    assert _dossier_conversation(tmp_path, conv_id) == (
        tmp_path / "conversations" / conv_id
    )
    for mauvais in ("../evasion", "c_0123456789ab/..", "C:\\Windows\\evasion", "/tmp/x"):
        with pytest.raises(ValueError):
            _dossier_conversation(tmp_path, mauvais)


def test_ids_conversation_surs_preserves_et_active_id_remappe() -> None:
    surs = E.normaliser_etat(
        {
            "conversations": {
                "c_aaaaaaaaaaaa": {"id": "c_aaaaaaaaaaaa", "titre": "A", "cv": None},
                "c_bbbbbbbbbbbb": {"id": "c_bbbbbbbbbbbb", "titre": "B", "cv": None},
            },
            "active_id": "c_bbbbbbbbbbbb",
            "compteur": 2,
        }
    )
    assert set(surs["conversations"]) == {"c_aaaaaaaaaaaa", "c_bbbbbbbbbbbb"}
    assert surs["active_id"] == "c_bbbbbbbbbbbb"

    remappe = E.normaliser_etat(
        {
            "conversations": {
                "c_cccccccccccc": {"id": "c_cccccccccccc", "titre": "Sain", "cv": None},
                "../mauvais": {"id": "../mauvais", "titre": "Mauvais", "cv": None},
            },
            "active_id": "../mauvais",
            "compteur": 2,
        }
    )
    assert "c_cccccccccccc" in remappe["conversations"]
    assert remappe["active_id"] != "../mauvais"
    assert re.fullmatch(r"c_[0-9a-f]{12}", remappe["active_id"])
    assert remappe["conversations"][remappe["active_id"]]["titre"] == "Mauvais"


def test_cv_extract_413_precoce() -> None:
    client = TestClient(server.create_app())
    gros = b"x" * (6 * 1024 * 1024)
    reponse = client.post(
        "/api/cv/extract", files={"file": ("cv.txt", gros, "text/plain")}
    )
    assert reponse.status_code == 413
    assert "volumineux" in reponse.json()["detail"]


def test_assets_servis_dynamiquement_et_absent_404(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    index = "<html><body>JobPilot</body></html>"
    (dist / "index.html").write_text(index, encoding="utf-8")
    monkeypatch.setenv("JOBPILOT_FRONTEND_DIST", str(dist))
    client = TestClient(server.create_app())

    (dist / "assets" / "tard.js").write_text("console.log('tard')", encoding="utf-8")
    tard = client.get("/assets/tard.js")
    assert tard.status_code == 200
    assert tard.text == "console.log('tard')"
    assert client.get("/assets/absent.js").status_code == 404
    assert client.get("/conversations/abc").text == index


def test_auth_config_partielle_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JOBPILOT_UI_USER", "alice")
    with pytest.raises(auth.ConfigurationAuthIncomplete):
        auth.auth_requise()
    client = TestClient(server.create_app())
    assert client.get("/api/health").json() == {"status": "ok"}
    for methode, url in (
        ("get", "/api/me"),
        ("post", "/api/chat"),
        ("post", "/api/login"),
    ):
        reponse = getattr(client, methode)(url)
        assert reponse.status_code == 503, url
        assert "JOBPILOT_UI_PASSWORD" in reponse.json()["detail"]
        assert "JOBPILOT_UI_USER" in reponse.json()["detail"]

    monkeypatch.delenv("JOBPILOT_UI_USER")
    monkeypatch.setenv("JOBPILOT_UI_PASSWORD", "secret")
    with pytest.raises(auth.ConfigurationAuthIncomplete):
        auth.auth_requise()
    assert client.get("/api/me").status_code == 503


def test_tokens_expire_tamper_autre_user_et_cookies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JOBPILOT_UI_USER", "alice")
    monkeypatch.setenv("JOBPILOT_UI_PASSWORD", "secret")
    assert auth.verifier_token(auth.creer_token("alice", duree=-10)) is None
    valide = auth.creer_token("alice")
    assert auth.verifier_token(valide) == "alice"
    fin = "A" if valide[-1] != "A" else "B"
    assert auth.verifier_token(valide[:-1] + fin) is None
    assert auth.verifier_token(auth.creer_token("bob")) is None
    assert auth.verifier_token("pas-un-token") is None

    client = TestClient(server.create_app())
    client.cookies.set(auth.COOKIE_SESSION, auth.creer_token("alice", duree=-10))
    assert client.get("/api/me").json()["authenticated"] is False
    assert client.post("/api/chat", json={"question": "q"}).status_code == 401
    client.cookies.clear()
    client.cookies.set(auth.COOKIE_SESSION, auth.creer_token("bob"))
    assert client.get("/api/me").json()["authenticated"] is False
    client.cookies.clear()
    client.cookies.set(auth.COOKIE_SESSION, valide)
    assert client.get("/api/me").json() == {
        "auth_required": True,
        "authenticated": True,
        "user": "alice",
    }

    client.cookies.clear()
    bon = client.post("/api/login", json={"username": "alice", "password": "secret"})
    assert bon.status_code == 200
    assert "secure" not in bon.headers.get("set-cookie", "").lower()
    sortie = client.post("/api/logout")
    assert sortie.status_code == 200
    entete_sortie = sortie.headers.get("set-cookie", "").lower()
    assert "jobpilot_session=" in entete_sortie
    assert "max-age=0" in entete_sortie
    assert client.get("/api/me").json()["authenticated"] is False

    monkeypatch.setenv("JOBPILOT_COOKIE_SECURE", "1")
    bon_secure = client.post(
        "/api/login", json={"username": "alice", "password": "secret"}
    )
    assert "; secure" in bon_secure.headers.get("set-cookie", "").lower()
    sortie_secure = client.post("/api/logout")
    assert "; secure" in sortie_secure.headers.get("set-cookie", "").lower()

    monkeypatch.delenv("JOBPILOT_COOKIE_SECURE")
    proxy = client.post(
        "/api/login",
        json={"username": "alice", "password": "secret"},
        headers={"X-Forwarded-Proto": "https"},
    )
    assert "; secure" in proxy.headers.get("set-cookie", "").lower()


def test_cv_filename_traversee_et_pdf_docx_corrompus() -> None:
    client = TestClient(server.create_app())
    contenu = b"# Jean Dupont\n\nData analyst Python SQL, 5 ans d'experience.\n"
    traverse = client.post(
        "/api/cv/extract",
        files={"file": ("../../evil.txt", contenu, "text/plain")},
    )
    assert traverse.status_code == 200
    assert traverse.json()["nom"] == "evil.txt"
    assert not (ROOT / "evil.txt").exists()
    assert not (ROOT.parent / "evil.txt").exists()

    traverse_win = client.post(
        "/api/cv/extract",
        files={"file": ("..\\..\\evil.txt", contenu, "text/plain")},
    )
    assert traverse_win.status_code == 200
    assert traverse_win.json()["nom"] == "evil.txt"

    pdf = client.post(
        "/api/cv/extract",
        files={"file": ("cv.pdf", b"%PDF-1.4 fichier casse", "application/pdf")},
    )
    assert pdf.status_code == 400
    assert pdf.json()["detail"]

    docx = client.post(
        "/api/cv/extract",
        files={
            "file": (
                "cv.docx",
                b"pas un zip docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx.status_code == 400
    assert docx.json()["detail"]


def test_chat_sse_streaming_incremental(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "RACINE_SORTIE", tmp_path)
    monkeypatch.setattr(server, "charger_ressources", lambda: FakeRessources())
    debloque = threading.Event()

    def flux_bloque(
        niveau, client, question, *, ctx=None, retriever=None, historique=None, resume="", **kwargs
    ):
        yield {"type": "token", "texte": "Premier"}
        if not debloque.wait(timeout=5):
            raise RuntimeError("le premier token n'est pas arrivé avant la fin du flux")
        yield {"type": "token", "texte": "Second"}
        yield {"type": "fin", "reponse": _reponse()}

    monkeypatch.setattr(streaming, "repondre_en_flux", flux_bloque)
    client = TestClient(server.create_app())
    evenements: list[tuple[str, dict[str, Any]]] = []
    with client.stream(
        "POST", "/api/chat", json={"question": "Question", "niveau": 2}
    ) as reponse:
        assert reponse.status_code == 200
        type_courant = ""
        for ligne in reponse.iter_lines():
            if ligne.startswith("event: "):
                type_courant = ligne[len("event: ") :]
            elif ligne.startswith("data: "):
                donnees = json.loads(ligne[len("data: ") :])
                evenements.append((type_courant, donnees))
                if type_courant == "token" and donnees.get("texte") == "Premier":
                    assert not debloque.is_set()
                    debloque.set()
    assert debloque.is_set()
    assert [t for t, _ in evenements] == ["token", "token", "fin"]
    assert "".join(d["texte"] for t, d in evenements if t == "token") == "PremierSecond"


def test_ressources_api_ne_charge_plus_le_snapshot() -> None:
    from dataclasses import fields

    from src.api.ressources import Ressources

    noms = {champ.name for champ in fields(Ressources)}
    assert "offres" not in noms
    source = (ROOT / "src" / "api" / "ressources.py").read_text(encoding="utf-8")
    assert "charger_snapshot" not in source


def test_charger_ressources_comportemental_sans_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src import matching as matching_mod
    from src.api import ressources as ressources_mod
    from src.llm import client as client_mod
    from src.rag import bm25 as bm25_mod
    from src.rag import corpus as corpus_mod
    from src.rag import dense as dense_mod
    from src.rag import retriever as retriever_mod

    appels: list[str] = []

    class FakeClient:
        pass

    class FakeBM25:
        def __init__(self, passages: Any) -> None:
            self.passages = passages

    class FakeDense:
        @staticmethod
        def load(chemin: Path) -> Any:
            appels.append("dense:" + str(chemin))
            return object()

    class FakeRetriever:
        def __init__(self, passages: Any, bm25: Any, dense: Any, client: Any) -> None:
            appels.append("retriever")
            self.passages = passages

    def charger_corpus_factice(dossier: Path) -> tuple[list[Any], list[Any]]:
        appels.append("corpus:" + str(dossier))
        return [], []

    def charger_profil_factice(chemin: Path) -> CVProfil:
        appels.append("profil:" + str(chemin))
        return CVProfil(nom="Test")

    def interdit_snapshot(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("charger_snapshot ne doit pas être appelé")

    monkeypatch.setattr(client_mod, "LLMClient", FakeClient)
    monkeypatch.setattr(matching_mod, "charger_profil_cv", charger_profil_factice)
    monkeypatch.setattr(bm25_mod, "BM25", FakeBM25)
    monkeypatch.setattr(corpus_mod, "charger_corpus", charger_corpus_factice)
    monkeypatch.setattr(corpus_mod, "charger_snapshot", interdit_snapshot)
    monkeypatch.setattr(dense_mod, "DenseIndex", FakeDense)
    monkeypatch.setattr(retriever_mod, "HybridRetriever", FakeRetriever)
    monkeypatch.setattr(ressources_mod, "_RESSOURCES", None)

    ressources = ressources_mod.charger_ressources()
    assert isinstance(ressources, ressources_mod.Ressources)
    assert ressources.passages == []
    assert ressources.retriever_base.passages == []
    assert not hasattr(ressources, "offres")
    assert any(appel.startswith("corpus:") for appel in appels)
    assert any(appel.startswith("profil:") for appel in appels)
    assert any(appel.startswith("dense:") for appel in appels)
    assert "retriever" in appels
