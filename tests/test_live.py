from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from src.agent.tools import (
    OUTILS,
    ContexteAgent,
    consulter_offre,
    outils_pour,
    rechercher_offres,
    rediger_lettre,
    scorer_matching,
)
from src.config import ROOT, settings
from src.levels import streaming
from src.llm.client import EvenementFlux, LLMResult
from src.schemas import CVProfil, Offre, PassageDoc, ReponseRAG
from src.sources import live as live_mod
from src.sources.jooble import JoobleSource
from src.sources.live import (
    LBA_URL,
    RechercheOffresLive,
    obtenir_recherche_live,
    reinitialiser_recherche_live,
)
from src.ui import etat as E
from src.ui.chat import executer_tour


class FakeResponse:
    def __init__(self, data: Any = None, status_code: int = 200) -> None:
        self._data = data if data is not None else {}
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            requete = httpx.Request("GET", "https://example.test")
            raise httpx.HTTPStatusError(
                "erreur", request=requete, response=httpx.Response(self.status_code, request=requete)
            )

    def json(self) -> Any:
        return self._data


def _job(
    source_id: str,
    titre: str,
    entreprise: str,
    adresse: str,
    url: str = "https://example.test/offre",
    rome_codes: list[str] | None = None,
    description: str = "Description",
) -> dict[str, Any]:
    return {
        "identifier": {"id": source_id, "partner_job_id": None, "partner_label": "partner"},
        "workplace": {
            "name": entreprise,
            "brand": None,
            "legal_name": None,
            "location": {"address": adresse, "geopoint": None},
        },
        "apply": {"url": url, "recipient_id": None},
        "contract": {"type": ["Apprentissage"], "remote": None},
        "offer": {
            "title": titre,
            "description": description,
            "desired_skills": [],
            "rome_codes": rome_codes or ["M1805"],
            "publication": {"creation": "2026-12-01T10:00:00Z", "expiration": None},
            "status": "active",
        },
        "is_delegated": False,
    }


@pytest.fixture(autouse=True)
def _reset_singleton():
    reinitialiser_recherche_live()
    yield
    reinitialiser_recherche_live()


def _settings_lba():
    return SimpleNamespace(
        la_bonne_alternance_api_key="test-key",
        jooble_api_key="",
        jooble_base_url="https://fr.jooble.org/api",
        jobpilot_live_jobs="1",
    )


def test_mapping_lba_et_filtrage(monkeypatch: pytest.MonkeyPatch) -> None:
    appels: list[dict[str, Any]] = []

    def faux_get(url, *, params=None, headers=None, timeout=None):
        appels.append({"url": url, "params": params, "headers": headers, "timeout": timeout})
        return FakeResponse(
            {
                "jobs": [
                    _job(
                        "lba-1",
                        "Data Scientist en alternance",
                        "Acme Data",
                        "10 rue de la Paix, 69001 Lyon",
                        "https://acme.test/offre/1",
                        description="Python machine learning",
                    ),
                    _job(
                        "lba-2",
                        "Boulanger",
                        "Boulangerie Paul",
                        "1 rue du Four, 69001 Lyon",
                        "https://boulanger.test/offre/2",
                        description="Pain et viennoiseries",
                        rome_codes=["D1102"],
                    ),
                ]
            }
        )

    monkeypatch.setattr(live_mod.httpx, "get", faux_get)
    live = RechercheOffresLive(settings=_settings_lba())
    resultat = live.rechercher("data scientist", contrat="alternance", ville="Lyon", limite=8)
    assert resultat is not None
    assert resultat["source"] == "labonnealternance"
    assert len(resultat["offres"]) == 1
    offre = resultat["offres"][0]
    assert offre.source == "labonnealternance"
    assert offre.id == "labonnealternance:lba-1"
    assert offre.titre == "Data Scientist en alternance"
    assert offre.entreprise == "Acme Data"
    assert offre.ville == "10 rue de la Paix, 69001 Lyon"
    assert offre.contrat == "Alternance"
    assert offre.url == "https://acme.test/offre/1"
    assert offre.raw["source"] == "La bonne alternance"
    assert "source" not in appels[0]["params"]
    appel = appels[0]
    assert appel["url"] == LBA_URL
    assert appel["headers"]["Authorization"] == "Bearer test-key"
    assert appel["params"]["latitude"] == pytest.approx(45.7640)
    assert appel["params"]["longitude"] == pytest.approx(4.8357)
    assert appel["params"]["radius"] == 30


def test_lba_filtre_rome_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    def faux_get(url, **kwargs):
        return FakeResponse(
            {
                "jobs": [
                    _job(
                        "lba-rome-1",
                        "Employé polyvalent",
                        "Acme",
                        "Lyon",
                        rome_codes=["M1805"],
                        description="Mise en rayon",
                    ),
                    _job(
                        "lba-rome-2",
                        "Employé polyvalent",
                        "Acme",
                        "Lyon",
                        rome_codes=["D1102"],
                        description="Mise en rayon",
                    ),
                ]
            }
        )

    monkeypatch.setattr(live_mod.httpx, "get", faux_get)
    live = RechercheOffresLive(settings=_settings_lba())
    resultat = live.rechercher("m1805", contrat="alternance", ville="Lyon")
    assert resultat is not None
    assert [o.source_id for o in resultat["offres"]] == ["lba-rome-1"]
    assert live_mod._aplatir_codes([["M1805"], "D1102"]) == ["M1805", "D1102"]


def test_lba_contrat_stage_ne_declenche_pas_lba(monkeypatch: pytest.MonkeyPatch) -> None:
    appels: list[str] = []

    def faux_get(url, **kwargs):
        appels.append(url)
        return FakeResponse({"jobs": []})

    monkeypatch.setattr(live_mod.httpx, "get", faux_get)
    live = RechercheOffresLive(settings=_settings_lba())
    assert live.rechercher("data", contrat="stage", ville="Lyon") is None
    assert appels == []


@pytest.mark.parametrize(
    "fake",
    [
        lambda *a, **k: FakeResponse({}, status_code=401),
        lambda *a, **k: (_ for _ in ()).throw(httpx.TimeoutException("timeout")),
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")),
    ],
)
def test_lba_erreurs_renvoient_none(monkeypatch: pytest.MonkeyPatch, fake) -> None:
    monkeypatch.setattr(live_mod.httpx, "get", fake)
    live = RechercheOffresLive(settings=_settings_lba())
    assert live.rechercher("data", contrat="alternance", ville="Lyon") is None


def test_jooble_transmet_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    vus: dict[str, Any] = {}

    def faux_post(url, *, json=None, headers=None, timeout=None):
        vus.update(url=url, json=json, timeout=timeout)
        return FakeResponse({"jobs": []})

    monkeypatch.setattr(httpx, "post", faux_post)
    s = SimpleNamespace(jooble_api_key="cle-jooble", jooble_base_url="https://fr.jooble.org/api")
    JoobleSource(s).search("data", location="Lyon", timeout=8.0)
    assert vus["timeout"] == 8.0
    assert vus["url"] == "https://fr.jooble.org/api/cle-jooble"


def test_cache_ttl_et_url_invalide(monkeypatch: pytest.MonkeyPatch) -> None:
    compteur = {"get": 0, "post": 0}
    horloge = {"t": 100.0}

    def faux_get(url, **kwargs):
        compteur["get"] += 1
        return FakeResponse(
            {"jobs": [_job("lba-1", "Data Scientist", "Acme", "Paris", "javascript:alert(1)")]}
        )

    def faux_post(url, **kwargs):
        compteur["post"] += 1
        return FakeResponse(
            {
                "jobs": [
                    {
                        "id": "j-1",
                        "title": "Data Analyst stage",
                        "company": "Acme",
                        "location": "Paris",
                        "type": "Stage",
                        "snippet": "python",
                        "link": "ftp://invalide.test/offre",
                    }
                ]
            }
        )

    monkeypatch.setattr(live_mod.httpx, "get", faux_get)
    monkeypatch.setattr(live_mod.httpx, "post", faux_post)
    monkeypatch.setattr(live_mod.time, "monotonic", lambda: horloge["t"])

    live = RechercheOffresLive(settings=_settings_lba())
    premier = live.rechercher("data", contrat="alternance", ville="Paris", limite=8)
    second = live.rechercher("data", contrat="alternance", ville="Paris", limite=8)
    assert premier is not None and second is not None
    assert compteur["get"] == 1
    assert premier["offres"][0].url == ""

    horloge["t"] += 601.0
    live.rechercher("data", contrat="alternance", ville="Paris", limite=8)
    assert compteur["get"] == 2

    s = SimpleNamespace(
        la_bonne_alternance_api_key="",
        jooble_api_key="cle-jooble",
        jooble_base_url="https://fr.jooble.org/api",
        jobpilot_live_jobs="1",
    )
    live_jooble = RechercheOffresLive(settings=s)
    resultat = live_jooble.rechercher("data", contrat="stage", ville="Paris", limite=8)
    assert resultat is not None
    assert resultat["source"] == "jooble"
    assert resultat["offres"][0].url == ""
    assert resultat["offres"][0].source == "jooble"


def _settings_jooble() -> Any:
    return SimpleNamespace(
        la_bonne_alternance_api_key="",
        jooble_api_key="cle-jooble",
        jooble_base_url="https://fr.jooble.org/api",
        jobpilot_live_jobs="1",
    )


def _faux_post_jooble(compteur: dict[str, int], jobs: list[dict[str, Any]] | None = None):
    def faux_post(url, **kwargs):
        compteur["post"] += 1
        if jobs is not None:
            return FakeResponse({"jobs": jobs})
        return FakeResponse(
            {
                "jobs": [
                    {
                        "id": f"j-{compteur['post']}",
                        "title": "Data Analyst stage",
                        "company": "Acme",
                        "location": "Paris",
                        "type": "Stage",
                        "snippet": "python",
                        "link": "https://example.test/offre",
                    }
                ]
            }
        )

    return faux_post


def test_jooble_plafond_cache_et_negatif_non_comptes(monkeypatch: pytest.MonkeyPatch) -> None:
    compteur = {"post": 0}
    monkeypatch.setattr(live_mod.httpx, "post", _faux_post_jooble(compteur))
    live = RechercheOffresLive(settings=_settings_jooble(), max_appels_jooble_jour=100)

    premier = live.rechercher("data", contrat="stage", ville="Paris", limite=8)
    second = live.rechercher("data", contrat="stage", ville="Paris", limite=8)
    assert premier is not None and second is not None
    assert compteur["post"] == 1
    assert live._appels_jooble_jour == 1

    autre = live.rechercher("python", contrat="stage", ville="Paris", limite=8)
    assert autre is not None
    assert compteur["post"] == 2
    assert live._appels_jooble_jour == 2

    negatif = RechercheOffresLive(settings=_settings_jooble(), max_appels_jooble_jour=100)
    monkeypatch.setattr(live_mod.httpx, "post", _faux_post_jooble(compteur, jobs=[]))
    avant = compteur["post"]
    assert negatif.rechercher("data", contrat="stage", ville="Paris", limite=8) is None
    assert negatif.rechercher("data", contrat="stage", ville="Paris", limite=8) is None
    assert compteur["post"] == avant + 1
    assert negatif._appels_jooble_jour == 1


def test_jooble_plafond_quotidien_et_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    compteur = {"post": 0}
    faux_post = _faux_post_jooble(compteur)
    monkeypatch.setattr(live_mod.httpx, "post", faux_post)
    live = RechercheOffresLive(settings=_settings_jooble(), max_appels_jooble_jour=2)

    assert live.rechercher("data", contrat="stage", ville="Paris", limite=8) is not None
    assert live.rechercher("python", contrat="stage", ville="Paris", limite=8) is not None
    assert live._appels_jooble_jour == 2

    assert live.rechercher("sql", contrat="stage", ville="Paris", limite=8) is None
    assert compteur["post"] == 2
    assert live._appels_jooble_jour == 2


def test_jooble_plafond_remis_a_zero_nouveau_jour_utc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    compteur = {"post": 0}
    monkeypatch.setattr(live_mod.httpx, "post", _faux_post_jooble(compteur))
    live = RechercheOffresLive(settings=_settings_jooble(), max_appels_jooble_jour=1)
    live._jour_jooble = date(2000, 1, 1)
    live._appels_jooble_jour = 1

    assert live.rechercher("data", contrat="stage", ville="Paris", limite=8) is not None
    assert compteur["post"] == 1
    assert live._appels_jooble_jour == 1
    assert live._jour_jooble == datetime.now(UTC).date()

    assert live.rechercher("python", contrat="stage", ville="Paris", limite=8) is None
    assert compteur["post"] == 1
    assert live._appels_jooble_jour == 1


def test_jooble_plafond_ne_compte_pas_lba(monkeypatch: pytest.MonkeyPatch) -> None:
    compteur = {"get": 0, "post": 0}

    def faux_get(url, **kwargs):
        compteur["get"] += 1
        return FakeResponse({"jobs": [_job("lba-1", "Data Analyst", "Acme", "Paris")]})

    monkeypatch.setattr(live_mod.httpx, "get", faux_get)
    monkeypatch.setattr(live_mod.httpx, "post", _faux_post_jooble(compteur))
    settings_live = _settings_jooble()
    settings_live.la_bonne_alternance_api_key = "cle-lba"
    live = RechercheOffresLive(settings=settings_live, max_appels_jooble_jour=1)

    resultat = live.rechercher("data", contrat="alternance", ville="Paris", limite=8)
    assert resultat is not None
    assert resultat["source"] == "labonnealternance"
    assert compteur["get"] == 1
    assert compteur["post"] == 0
    assert live._appels_jooble_jour == 0


def _offres_snapshot() -> dict[str, Offre]:
    offres: dict[str, Offre] = {}
    for numero in range(1, 269):
        offres[f"O{numero:03d}"] = Offre(
            id=f"jooble:src-{numero}",
            source="jooble",
            source_id=f"src-{numero}",
            titre=f"Data Analyst {numero}",
            entreprise="Acme",
            ville="Paris",
            contrat="Alternance",
            description="Python SQL data",
        )
    return offres


def _contexte(
    offres: dict[str, Offre],
    recherche_live: Any = None,
    *,
    repli_snapshot: bool = True,
    base_codes_live: int = 0,
) -> ContexteAgent:
    return ContexteAgent(
        offres=offres,
        passages=[],
        profil=CVProfil(nom="Test", competences=["python", "sql"]),
        recherche_live=recherche_live,
        repli_snapshot=repli_snapshot,
        base_codes_live=base_codes_live,
    )


class _FakeLive:
    def __init__(self, offres: list[Offre] | None = None, exc: Exception | None = None) -> None:
        self._offres = offres or []
        self._exc = exc

    def rechercher(self, requete, contrat="tous", ville="", limite=8):
        if self._exc is not None:
            raise self._exc
        if not self._offres:
            return None
        return {"source": "labonnealternance", "offres": list(self._offres)}


def test_rechercher_offres_live_en_tete_et_codes() -> None:
    offre_live = Offre(
        id="labonnealternance:lba-1",
        source="labonnealternance",
        source_id="lba-1",
        titre="Data Scientist en alternance",
        entreprise="Acme Data",
        ville="Paris",
        contrat="Alternance",
        description="Python machine learning data",
        url="https://acme.test/offre",
        raw={"source": "La bonne alternance"},
    )
    ctx_sans = _contexte(_offres_snapshot())
    ctx = _contexte(_offres_snapshot(), _FakeLive([offre_live]))
    resultat_sans = rechercher_offres(ctx_sans, "data analyst", limite=8)
    resultat = rechercher_offres(ctx, "data analyst", limite=8)
    assert resultat["source"] == "labonnealternance"
    assert resultat["offres"][0]["offre_id"] == "O269"
    assert resultat["offres"][0]["titre"] == "Data Scientist en alternance"
    assert "O269" in ctx.offres
    assert ctx.resoudre("labonnealternance:lba-1") == "O269"
    classement = scorer_matching(ctx, ["O269"])
    assert classement["classement"]
    assert classement["classement"][0]["offre_id"] == "O269"

    ctx_vide = _contexte(_offres_snapshot())
    assert rechercher_offres(ctx_vide, "data analyst", limite=8) == resultat_sans
    assert "source" not in resultat_sans


def test_rechercher_offres_live_exception_repli_snapshot() -> None:
    ctx_sans = _contexte(_offres_snapshot())
    ctx = _contexte(_offres_snapshot(), _FakeLive(exc=RuntimeError("boom")))
    resultat_sans = rechercher_offres(ctx_sans, "data analyst", limite=8)
    resultat = rechercher_offres(ctx, "data analyst", limite=8)
    assert resultat == resultat_sans
    assert "source" not in resultat


def test_obtenir_recherche_live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "la_bonne_alternance_api_key", "")
    monkeypatch.setattr(settings, "jooble_api_key", "")
    monkeypatch.setattr(settings, "jobpilot_live_jobs", "1")
    reinitialiser_recherche_live()
    assert obtenir_recherche_live() is None

    monkeypatch.setattr(settings, "la_bonne_alternance_api_key", "cle-lba")
    monkeypatch.setattr(settings, "jobpilot_live_jobs", "0")
    reinitialiser_recherche_live()
    assert obtenir_recherche_live() is None

    monkeypatch.setattr(settings, "jobpilot_live_jobs", "1")
    reinitialiser_recherche_live()
    assert isinstance(obtenir_recherche_live(), RechercheOffresLive)

    reinitialiser_recherche_live()
    monkeypatch.setattr(settings, "la_bonne_alternance_api_key", "")
    monkeypatch.setattr(settings, "jooble_api_key", "cle-jooble")
    assert isinstance(obtenir_recherche_live(), RechercheOffresLive)


class _FakeRessources:
    def __init__(self) -> None:
        self.offres = {
            "O001": Offre(
                id="jooble:src-1",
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
        self.retriever_base = SimpleNamespace(nom="base")

    def retriever_pour_cv(self, markdown: str) -> Any:
        return SimpleNamespace(nom="cv")


def _executer_et_capturer(
    ctx_vus: dict[str, Any], tmp_path: Path, ressources: Any = None
) -> None:
    def faux_flux(niveau, client, question, *, ctx=None, **kwargs):
        ctx_vus["ctx"] = ctx
        yield {"type": "fin", "reponse": ReponseRAG(demande="q", niveau=2, reponse="ok")}

    original = streaming.repondre_en_flux
    streaming.repondre_en_flux = faux_flux
    try:
        list(
            executer_tour(
                etat=E.normaliser_etat(None),
                question="Question",
                niveau=2,
                ressources=ressources if ressources is not None else _FakeRessources(),
                racine_sortie=tmp_path,
            )
        )
    finally:
        streaming.repondre_en_flux = original


def test_executer_tour_active_live_avec_cle(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vus: dict[str, Any] = {}
    monkeypatch.setattr(settings, "la_bonne_alternance_api_key", "cle-factice")
    monkeypatch.setattr(settings, "jooble_api_key", "")
    monkeypatch.setattr(settings, "jobpilot_live_jobs", "1")
    reinitialiser_recherche_live()
    _executer_et_capturer(vus, tmp_path)
    assert vus["ctx"].recherche_live is not None


def test_executer_tour_sans_cle_live_desactive(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    vus: dict[str, Any] = {}
    monkeypatch.setattr(settings, "la_bonne_alternance_api_key", "")
    monkeypatch.setattr(settings, "jooble_api_key", "")
    reinitialiser_recherche_live()
    _executer_et_capturer(vus, tmp_path)
    assert vus["ctx"].recherche_live is None


def test_eval_ne_cable_pas_le_live() -> None:
    source = (ROOT / "eval" / "eval.py").read_text(encoding="utf-8")
    assert "recherche_live" not in source
    assert "obtenir_recherche_live" not in source
    ctx = ContexteAgent(offres={}, passages=[], profil=CVProfil())
    assert ctx.recherche_live is None


def _offre_live() -> Offre:
    return Offre(
        id="labonnealternance:lba-1",
        source="labonnealternance",
        source_id="lba-1",
        titre="Data Scientist en alternance",
        entreprise="Acme Data",
        ville="Paris",
        contrat="Alternance",
        description="Python machine learning data",
        url="https://acme.test/offre",
        raw={"source": "La bonne alternance"},
    )


def _settings_deux_fournisseurs() -> Any:
    return SimpleNamespace(
        la_bonne_alternance_api_key="cle-lba",
        jooble_api_key="cle-jooble",
        jooble_base_url="https://fr.jooble.org/api",
        jobpilot_live_jobs="1",
    )


def test_strict_sans_live_erreur_et_aucune_offre_snapshot() -> None:
    ctx = _contexte(_offres_snapshot(), None, repli_snapshot=False)
    resultat = rechercher_offres(ctx, "data analyst", limite=8)
    assert "erreur" in resultat
    assert "live" in resultat["erreur"].lower()
    assert resultat["offres"] == []
    assert resultat["nombre"] == 0


@pytest.mark.parametrize(
    "fake_live",
    [
        _FakeLive(exc=RuntimeError("boom")),
        _FakeLive(offres=[]),
    ],
)
def test_strict_live_echec_erreur_sans_repli_snapshot(fake_live: Any) -> None:
    ctx = _contexte(_offres_snapshot(), fake_live, repli_snapshot=False)
    resultat = rechercher_offres(ctx, "data analyst", limite=8)
    assert "erreur" in resultat
    assert resultat["offres"] == []
    assert "snapshot" in resultat["erreur"] or "live" in resultat["erreur"].lower()


def test_strict_live_ok_uniquement_offres_live_et_codes_apres_base() -> None:
    ctx_snapshot = _contexte(
        _offres_snapshot(), _FakeLive([_offre_live()]), repli_snapshot=False
    )
    resultat = rechercher_offres(ctx_snapshot, "data analyst", limite=8)
    assert resultat["nombre"] == 1
    assert [offre["offre_id"] for offre in resultat["offres"]] == ["O269"]
    assert resultat["offres"][0]["titre"] == "Data Scientist en alternance"
    assert resultat["sources"] == ["La bonne alternance"]
    assert "La bonne alternance" in resultat["source"]
    assert resultat["live"] is True
    assert ctx_snapshot.offres["O269"].id == "labonnealternance:lba-1"

    ctx_app = _contexte(
        {}, _FakeLive([_offre_live()]), repli_snapshot=False, base_codes_live=268
    )
    resultat_app = rechercher_offres(ctx_app, "data analyst", limite=8)
    assert [offre["offre_id"] for offre in resultat_app["offres"]] == ["O269"]
    assert resultat_app["sources"] == ["La bonne alternance"]


def test_outils_strict_sur_offre_live_sans_passages(tmp_path: Path) -> None:
    class FauxClientLettre:
        def __init__(self) -> None:
            self.messages: list[dict[str, str]] | None = None

        def chat(self, messages: Any, **kwargs: Any) -> Any:
            self.messages = messages
            return SimpleNamespace(
                text="Madame, Monsieur,\n\nCandidature pour l'offre.\n",
                finish_reason="stop",
            )

    client = FauxClientLettre()
    ctx = ContexteAgent(
        offres={},
        passages=[],
        profil=CVProfil(nom="Test", competences=["python"]),
        client=client,
        suivi_path=tmp_path / "suivi.xlsx",
        sortie_dir=tmp_path / "out",
        repli_snapshot=False,
        base_codes_live=268,
        recherche_live=_FakeLive([_offre_live()]),
    )
    resultat = rechercher_offres(ctx, "data", limite=8)
    code = resultat["offres"][0]["offre_id"]
    assert code == "O269"

    detail = consulter_offre(ctx, code)
    assert detail["passages"] == []
    assert detail["titre"] == "Data Scientist en alternance"
    assert detail["url"] == "https://acme.test/offre"

    score = scorer_matching(ctx, [code])
    assert score["classement"][0]["offre_id"] == code

    lettre = rediger_lettre(ctx, code)
    assert "erreur" not in lettre
    assert client.messages is not None
    prompt = client.messages[-1]["content"]
    assert "Python machine learning data" in prompt
    assert "ne cite pas de source" in prompt
    assert lettre["citations"] == []
    assert lettre["citations_inconnues"] == []


def test_detail_un_fournisseur_en_echec_autre_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def faux_get(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom")

    compteur = {"post": 0}
    monkeypatch.setattr(live_mod.httpx, "get", faux_get)
    monkeypatch.setattr(
        live_mod.httpx,
        "post",
        _faux_post_jooble(
            compteur,
            jobs=[
                {
                    "id": "j-1",
                    "title": "Data Analyst Alternance",
                    "company": "Beta",
                    "location": "Paris",
                    "type": "Alternance",
                    "snippet": "python",
                    "link": "https://example.test/offre",
                }
            ],
        ),
    )
    live = RechercheOffresLive(settings=_settings_deux_fournisseurs())
    detail = live.rechercher_detail("data", contrat="alternance", ville="Paris", limite=8)
    assert len(detail["offres"]) == 1
    assert detail["sources"] == ["jooble"]
    assert detail["noms_sources"] == ["Jooble"]
    assert "erreur" not in detail
    statuts = {d["source"]: d["statut"] for d in detail["fournisseurs"]}
    assert statuts == {"labonnealternance": "erreur", "jooble": "ok"}

    ctx = _contexte({}, live, repli_snapshot=False)
    resultat = rechercher_offres(
        ctx, "data", contrat="alternance", ville="Paris", limite=8
    )
    assert resultat["nombre"] == 1
    assert resultat["sources"] == ["Jooble"]
    assert "Jooble" in resultat["source"]
    assert ctx.offres[resultat["offres"][0]["offre_id"]].source == "jooble"


def test_detail_deux_fournisseurs_et_resume_live(monkeypatch: pytest.MonkeyPatch) -> None:
    def faux_get(url: Any, **kwargs: Any) -> Any:
        return FakeResponse(
            {"jobs": [_job("lba-1", "Data Analyst Alternance", "Acme", "Paris")]}
        )

    compteur = {"post": 0}
    monkeypatch.setattr(live_mod.httpx, "get", faux_get)
    monkeypatch.setattr(
        live_mod.httpx,
        "post",
        _faux_post_jooble(
            compteur,
            jobs=[
                {
                    "id": "j-1",
                    "title": "Data Analyst Alternance",
                    "company": "Beta",
                    "location": "Paris",
                    "type": "Alternance",
                    "snippet": "python",
                    "link": "https://example.test/offre",
                }
            ],
        ),
    )
    live = RechercheOffresLive(settings=_settings_deux_fournisseurs())
    detail = live.rechercher_detail("data", contrat="alternance", ville="Paris", limite=8)
    assert len(detail["offres"]) == 2
    assert detail["noms_sources"] == ["La bonne alternance", "Jooble"]
    assert detail["source"] == "La bonne alternance + Jooble"

    ctx = _contexte({}, live, repli_snapshot=False, base_codes_live=268)
    resultat = rechercher_offres(
        ctx, "data", contrat="alternance", ville="Paris", limite=8
    )
    assert resultat["nombre"] == 2
    assert resultat["sources"] == ["La bonne alternance", "Jooble"]
    codes = [offre["offre_id"] for offre in resultat["offres"]]
    assert codes == ["O269", "O270"]
    resume = streaming._resume_fin("rechercher_offres", resultat)
    assert "2 offres live" in resume
    assert "Jooble" in resume
    assert "La bonne alternance" in resume
    assert "O269" in resume


def test_erreurs_live_sans_fuite_de_cle(monkeypatch: pytest.MonkeyPatch) -> None:
    cle_jooble = "cle-jooble-super-secrete-123"
    s = SimpleNamespace(
        la_bonne_alternance_api_key="",
        jooble_api_key=cle_jooble,
        jooble_base_url="https://fr.jooble.org/api",
        jobpilot_live_jobs="1",
    )

    def post_429(url: str, **kwargs: Any) -> Any:
        assert cle_jooble in url
        requete = httpx.Request("POST", url)
        reponse = httpx.Response(429, request=requete)
        raise httpx.HTTPStatusError(f"HTTP 429 pour {url}", request=requete, response=reponse)

    monkeypatch.setattr(live_mod.httpx, "post", post_429)
    live = RechercheOffresLive(settings=s)
    detail = live.rechercher_detail("data", contrat="stage", ville="Paris")
    texte = json.dumps(detail, ensure_ascii=False)
    assert "429" in detail["erreur"] or "limite" in detail["erreur"]
    assert cle_jooble not in texte

    live_quota = RechercheOffresLive(settings=s, max_appels_jooble_jour=0)
    detail_quota = live_quota.rechercher_detail("data", contrat="stage", ville="Paris")
    assert "quota" in detail_quota["erreur"].lower()
    assert cle_jooble not in json.dumps(detail_quota, ensure_ascii=False)

    def post_secret(url: str, **kwargs: Any) -> Any:
        raise RuntimeError(f"boom {url}")

    monkeypatch.setattr(live_mod.httpx, "post", post_secret)
    live_generique = RechercheOffresLive(settings=s)
    detail_generique = live_generique.rechercher_detail(
        "data", contrat="stage", ville="Paris"
    )
    assert cle_jooble not in json.dumps(detail_generique, ensure_ascii=False)
    assert "RuntimeError" in detail_generique["erreur"]


def test_erreurs_lba_et_aucune_offre_distinctes(monkeypatch: pytest.MonkeyPatch) -> None:
    cle_lba = "cle-lba-secrete"
    s = SimpleNamespace(
        la_bonne_alternance_api_key=cle_lba,
        jooble_api_key="",
        jooble_base_url="https://fr.jooble.org/api",
        jobpilot_live_jobs="1",
    )
    monkeypatch.setattr(live_mod.httpx, "get", lambda *a, **k: FakeResponse({}, status_code=429))
    live = RechercheOffresLive(settings=s)
    detail = live.rechercher_detail("data", contrat="alternance", ville="Paris")
    assert "429" in detail["erreur"] and "60" in detail["erreur"]
    assert cle_lba not in json.dumps(detail, ensure_ascii=False)

    monkeypatch.setattr(live_mod.httpx, "get", lambda *a, **k: FakeResponse({"jobs": []}))
    live_vide = RechercheOffresLive(settings=s)
    detail_vide = live_vide.rechercher_detail("data", contrat="alternance", ville="Paris")
    assert "aucune offre live trouvée" in detail_vide["erreur"]
    assert detail_vide["offres"] == []


def test_detail_live_desactive_et_cles_absentes() -> None:
    s_desactive = SimpleNamespace(
        la_bonne_alternance_api_key="cle-lba",
        jooble_api_key="",
        jooble_base_url="https://fr.jooble.org/api",
        jobpilot_live_jobs="0",
    )
    detail = RechercheOffresLive(settings=s_desactive).rechercher_detail("data")
    assert "désactivée" in detail["erreur"]

    s_vide = SimpleNamespace(
        la_bonne_alternance_api_key="",
        jooble_api_key="",
        jooble_base_url="https://fr.jooble.org/api",
        jobpilot_live_jobs="1",
    )
    detail_vide = RechercheOffresLive(settings=s_vide).rechercher_detail("data")
    assert "absentes" in detail_vide["erreur"]


def test_executer_tour_cable_mode_strict_offres_vides_et_base_codes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(settings, "la_bonne_alternance_api_key", "cle-factice")
    monkeypatch.setattr(settings, "jooble_api_key", "")
    monkeypatch.setattr(settings, "jobpilot_live_jobs", "1")
    reinitialiser_recherche_live()
    ressources = _FakeRessources()
    ressources.passages = [
        PassageDoc(
            id="O268§1",
            doc_id="O268",
            doc_type="offre",
            section="Description",
            numero=1,
            texte="Data",
        )
    ]
    vus: dict[str, Any] = {}
    _executer_et_capturer(vus, tmp_path, ressources=ressources)
    ctx = vus["ctx"]
    assert ctx.repli_snapshot is False
    assert ctx.offres == {}
    assert ctx.base_codes_live == 268
    assert ctx.recherche_live is not None


def test_detail_reponse_lba_malformee_n_empeche_pas_jooble(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job = _job("lba-1", "Data Analyst Alternance", "Acme", "Paris")
    job["offer"] = ["malformee"]
    monkeypatch.setattr(
        live_mod.httpx, "get", lambda *a, **k: FakeResponse({"jobs": [job]})
    )
    compteur = {"post": 0}
    monkeypatch.setattr(
        live_mod.httpx,
        "post",
        _faux_post_jooble(
            compteur,
            jobs=[
                {
                    "id": "j-1",
                    "title": "Data Analyst Alternance",
                    "company": "Beta",
                    "location": "Paris",
                    "type": "Alternance",
                    "snippet": "python",
                    "link": "https://example.test/offre",
                }
            ],
        ),
    )
    live = RechercheOffresLive(settings=_settings_deux_fournisseurs())
    monkeypatch.setattr(live, "_mapper_lba", lambda _job: _offre_live())
    detail = live.rechercher_detail("data", contrat="alternance", ville="Paris", limite=8)
    assert "jooble" in detail["sources"]
    assert any(offre.source == "jooble" for offre in detail["offres"])


def test_detail_exception_fournisseur_isolee_jooble_livre(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    compteur = {"post": 0}
    monkeypatch.setattr(
        live_mod.httpx,
        "post",
        _faux_post_jooble(
            compteur,
            jobs=[
                {
                    "id": "j-1",
                    "title": "Data Analyst Alternance",
                    "company": "Beta",
                    "location": "Paris",
                    "type": "Alternance",
                    "snippet": "python",
                    "link": "https://example.test/offre",
                }
            ],
        ),
    )
    live = RechercheOffresLive(settings=_settings_deux_fournisseurs())

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(live, "_chercher_lba_detail", boom)
    detail = live.rechercher_detail("data", contrat="alternance", ville="Paris", limite=8)
    assert detail["sources"] == ["jooble"]
    assert len(detail["offres"]) == 1
    statuts = {d["source"]: d["statut"] for d in detail["fournisseurs"]}
    assert statuts == {"labonnealternance": "erreur", "jooble": "ok"}
    lba = next(d for d in detail["fournisseurs"] if d["source"] == "labonnealternance")
    assert "RuntimeError" in lba["erreur"]


@pytest.mark.parametrize(
    ("fake_get", "attendu"),
    [
        (lambda *a, **k: FakeResponse({}, status_code=429), "429"),
        (
            lambda *a, **k: (_ for _ in ()).throw(httpx.TimeoutException("timeout")),
            "timeout",
        ),
    ],
)
def test_cache_erreur_conserve_statut_et_message(
    monkeypatch: pytest.MonkeyPatch, fake_get: Any, attendu: str
) -> None:
    appels = {"n": 0}

    def compte(*args: Any, **kwargs: Any) -> Any:
        appels["n"] += 1
        return fake_get(*args, **kwargs)

    monkeypatch.setattr(live_mod.httpx, "get", compte)
    live = RechercheOffresLive(settings=_settings_lba())
    premier = live.rechercher_detail("data", contrat="alternance", ville="Paris")
    second = live.rechercher_detail("data", contrat="alternance", ville="Paris")
    assert appels["n"] == 1
    assert premier["fournisseurs"][0]["statut"] == "erreur"
    assert second["fournisseurs"][0]["statut"] == "erreur"
    assert attendu in premier["erreur"]
    assert second["erreur"] == premier["erreur"]
    assert "aucune offre" not in second["erreur"]


def test_description_rechercher_offres_exacte_selon_mode() -> None:
    def description(outils: list[dict[str, Any]]) -> str:
        return next(
            outil["function"]["description"]
            for outil in outils
            if outil["function"]["name"] == "rechercher_offres"
        )

    assert "snapshot" in description(OUTILS)
    strict = description(outils_pour(False))
    assert "snapshot" not in strict
    assert "live" in strict.lower()
    assert description(outils_pour(True)) == description(OUTILS)


def _resultat_flux(
    texte: str, tool_calls: list[dict[str, Any]] | None = None
) -> LLMResult:
    message: dict[str, Any] = {"role": "assistant", "content": texte}
    if tool_calls:
        message["tool_calls"] = tool_calls
    raison = "tool_calls" if tool_calls else "stop"
    return LLMResult(
        text=texte.strip(),
        raw={"choices": [{"message": message, "finish_reason": raison}]},
        model="faux-modele",
        tokens_in=10,
        tokens_out=5,
        finish_reason=raison,
        tool_calls=tool_calls or [],
    )


class _FauxClientFlux:
    def __init__(
        self, appels_outils: list[dict[str, Any]], reponse_finale: str = "Terminé."
    ) -> None:
        self.appels_outils = appels_outils
        self.reponse_finale = reponse_finale
        self.appels: list[dict[str, Any]] = []

    def chat_stream(self, messages: Any, **kwargs: Any):
        index = len(self.appels)
        self.appels.append({"messages": list(messages), "kwargs": kwargs})
        if index < len(self.appels_outils):
            appel = self.appels_outils[index]
            yield EvenementFlux(
                type="fin", resultat=_resultat_flux("", [appel] if appel else [])
            )
        else:
            yield EvenementFlux(type="texte", texte=self.reponse_finale)
            yield EvenementFlux(
                type="fin", resultat=_resultat_flux(self.reponse_finale)
            )


def _appel_rechercher_offres(requete: str = "data") -> dict[str, Any]:
    return {
        "id": "call_1",
        "type": "function",
        "function": {
            "name": "rechercher_offres",
            "arguments": json.dumps({"requete": requete}),
        },
    }


def test_flux_strict_echec_recherche_live_evenement_outil_erreur(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cle = "cle-live-secrete-999"
    settings_live = _settings_lba()
    settings_live.la_bonne_alternance_api_key = cle
    live = RechercheOffresLive(settings=settings_live)
    monkeypatch.setattr(
        live,
        "_chercher_lba_detail",
        lambda *a, **k: ([], f"panne fournisseur avec {cle}"),
    )
    ctx = _contexte({}, live, repli_snapshot=False)
    client = _FauxClientFlux(
        [_appel_rechercher_offres()], reponse_finale="Aucune offre disponible."
    )
    evenements = list(
        streaming.repondre_en_flux(
            2,
            client,
            "Trouve des offres data",
            ctx=ctx,
            inclure_suivi=False,
            max_steps=3,
        )
    )
    outils = [e for e in evenements if e["type"] == "outil"]
    assert [e["statut"] for e in outils] == ["debut", "erreur"]
    assert outils[-1]["nom"] == "rechercher_offres"
    resume = outils[-1]["resume"]
    assert "échec de la recherche live" in resume
    assert "La bonne alternance" in resume
    assert "***" in resume
    assert cle not in json.dumps(outils, ensure_ascii=False)
    assert cle not in json.dumps(client.appels[1]["messages"], ensure_ascii=False)


def test_executer_tour_strict_declenche_reellement_rechercher_offres_live(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(settings, "la_bonne_alternance_api_key", "cle-factice")
    monkeypatch.setattr(settings, "jooble_api_key", "")
    monkeypatch.setattr(settings, "jobpilot_live_jobs", "1")
    reinitialiser_recherche_live()
    monkeypatch.setattr(
        live_mod.httpx,
        "get",
        lambda *a, **k: FakeResponse(
            {
                "jobs": [
                    _job("lba-live-1", "Data Analyst Alternance", "Acme", "Paris")
                ]
            }
        ),
    )
    ressources = _FakeRessources()
    ressources.passages = [
        PassageDoc(
            id="O268§1",
            doc_id="O268",
            doc_type="offre",
            section="Description",
            numero=1,
            texte="Data",
        )
    ]
    client = _FauxClientFlux(
        [_appel_rechercher_offres()], reponse_finale="Voici l'offre O269."
    )
    ressources.client = client
    mises_a_jour = list(
        executer_tour(
            etat=E.normaliser_etat(None),
            question="Trouve des offres data",
            niveau=2,
            ressources=ressources,
            racine_sortie=tmp_path,
        )
    )
    evenements = [
        m["evenement"]
        for m in mises_a_jour
        if not m["termine"] and "evenement" in m
    ]
    outils = [e for e in evenements if e["type"] == "outil"]
    assert [e["statut"] for e in outils] == ["debut", "ok"]
    assert outils[-1]["nom"] == "rechercher_offres"
    assert "1 offre live" in outils[-1]["resume"]
    assert "La bonne alternance" in outils[-1]["resume"]
    assert "O269" in outils[-1]["resume"]
    resultat_outil = json.loads(client.appels[1]["messages"][-1]["content"])
    assert resultat_outil["offres"][0]["offre_id"] == "O269"
    outils_exposes = client.appels[0]["kwargs"]["tools"]
    description = next(
        outil["function"]["description"]
        for outil in outils_exposes
        if outil["function"]["name"] == "rechercher_offres"
    )
    assert "snapshot" not in description
    assert "live" in description.lower()
    assert mises_a_jour[-1]["reponse_finale"].outils_appeles == ["rechercher_offres"]
