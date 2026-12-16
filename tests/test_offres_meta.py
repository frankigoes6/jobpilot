from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from src.agent.tools import ContexteAgent
from src.levels.streaming import repondre_en_flux
from src.llm.client import EvenementFlux, LLMResult
from src.offres_meta import collecter_offres, decrire_offre
from src.schemas import CVProfil, Offre, ReponseRAG
from src.ui.chat import infos_reponse


def _offre(
    code: str,
    *,
    titre: str = "Data Scientist",
    url: str = "",
    raw: dict[str, Any] | None = None,
) -> Offre:
    return Offre(
        id=f"jooble:{code}",
        source="jooble",
        source_id=code,
        titre=titre,
        entreprise=f"Entreprise {code}",
        ville="Lyon",
        contrat="Alternance",
        description="Python SQL data",
        url=url,
        raw=raw or {},
    )


def _resultat(texte: str, tool_calls: list[dict[str, Any]] | None = None) -> LLMResult:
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
        cost_usd=0.001,
        allowance_usd=0.0,
        latency_s=0.1,
        finish_reason=raison,
        tool_calls=tool_calls or [],
    )


class FauxClientFlux:
    def __init__(self, reponses: list[dict[str, Any]]) -> None:
        self.reponses = list(reponses)
        self.appels = 0

    def chat_stream(self, messages: Any, **kwargs: Any):
        spec = self.reponses[self.appels]
        self.appels += 1
        texte = spec.get("texte", "")
        if texte:
            yield EvenementFlux(type="texte", texte=texte)
        yield EvenementFlux(
            type="fin", resultat=_resultat(texte, spec.get("tool_calls"))
        )


def _contexte(tmp_path: Path, offres: dict[str, Offre]) -> ContexteAgent:
    return ContexteAgent(
        offres=offres,
        passages=[],
        profil=CVProfil(nom="Test", competences=["python", "sql"]),
        suivi_path=tmp_path / "suivi.xlsx",
        sortie_dir=tmp_path / "out",
        date_reference=date(2026, 12, 3),
    )


def test_decrire_offre_url_sure_source_label_et_description() -> None:
    offre = Offre(
        id="jooble:1",
        source="jooble",
        source_id="1",
        titre="Data Scientist",
        entreprise="Acme",
        ville="Lyon",
        contrat="",
        description="<p>Mission <b>data</b> " + "x" * 400 + "</p>",
        url="https://example.com/offre/1",
        raw={"source": "iscod.fr"},
    )
    decrite = decrire_offre("O084", offre)
    assert decrite["code"] == "O084"
    assert decrite["titre"] == "Data Scientist"
    assert decrite["entreprise"] == "Acme"
    assert decrite["ville"] == "Lyon"
    assert decrite["contrat"] == "Non précisé"
    assert decrite["url"] == "https://example.com/offre/1"
    assert decrite["source"] == "jooble"
    assert decrite["source_label"] == "iscod.fr"
    assert "<" not in decrite["description"]
    assert decrite["description"].startswith("Mission data x")
    assert len(decrite["description"]) == 300

    sans_source = decrire_offre("O001", _offre("O001", raw={}))
    assert sans_source["source_label"] == "jooble"
    assert sans_source["url"] == ""

    for url in (
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "",
        "pas une url",
        "ftp://example.com/x",
        "https://",
        "http:///chemin",
    ):
        assert decrire_offre("O002", _offre("O002", url=url))["url"] == "", url


def test_collecter_offres_outils_texte_ordre_et_inconnus() -> None:
    offres = {
        "O001": _offre("O001"),
        "O002": _offre("O002", url="https://example.com/2"),
    }
    resultats = [
        {"offres": [{"offre_id": "O002"}]},
        {
            "classement": [{"offre_id": "O001"}, {"offre_id": "O999"}],
            "offre_id": "O001",
            "passages": [{"passage_id": "O001§2"}, {"passage_id": "CV§1"}],
        },
    ]
    sorties = collecter_offres(offres, resultats, "Tableau : O001, O999 et O002. [O001§2]")
    assert [offre["code"] for offre in sorties] == ["O002", "O001"]
    assert all("§" not in offre["code"] for offre in sorties)
    assert sorties[0]["url"] == "https://example.com/2"
    assert sorties[1]["url"] == ""


def test_n2_flux_expose_les_offres_citees_dans_meta(tmp_path: Path) -> None:
    offres = {
        "O051": _offre("O051", titre="Data Scientist Lyon", url="https://a.example/51"),
        "O084": _offre(
            "O084",
            titre="Data Analyst Lyon",
            url="https://c.example/84",
            raw={"source": "iscod.fr"},
        ),
        "O248": _offre(
            "O248",
            titre="Data Engineer Lyon",
            url="javascript:alert(1)",
        ),
    }
    ctx = _contexte(tmp_path, offres)
    appels_outils = [
        {
            "id": "call_recherche",
            "type": "function",
            "function": {
                "name": "rechercher_offres",
                "arguments": json.dumps({"requete": "data", "ville": "Lyon"}),
            },
        },
        {
            "id": "call_score",
            "type": "function",
            "function": {
                "name": "scorer_matching",
                "arguments": json.dumps({"offre_ids": ["O051", "O248", "O084"]}),
            },
        },
    ]
    tableau = (
        "| Code | Poste |\n|---|---|\n"
        "| O051 | Data Scientist Lyon |\n"
        "| O248 | Data Engineer Lyon |\n"
        "| O084 | Data Analyst Lyon |\n"
        "| O999 | Inconnue |\n\n"
        "Sources : [O051§2]."
    )
    client = FauxClientFlux(
        [
            {"texte": "", "tool_calls": appels_outils},
            {"texte": tableau},
        ]
    )
    evenements = list(
        repondre_en_flux(2, client, "Trouve-moi des offres data à Lyon", ctx=ctx)
    )
    fin = evenements[-1]
    assert fin["type"] == "fin"
    reponse = fin["reponse"]
    assert reponse.citations == []
    codes = [offre["code"] for offre in reponse.offres]
    assert codes == ["O051", "O084", "O248"]
    assert all("§" not in code for code in codes)
    par_code = {offre["code"]: offre for offre in reponse.offres}
    assert par_code["O051"]["url"] == "https://a.example/51"
    assert par_code["O051"]["entreprise"] == "Entreprise O051"
    assert par_code["O084"]["source_label"] == "iscod.fr"
    assert par_code["O248"]["url"] == ""

    meta = infos_reponse(reponse, "", [], "")
    assert [offre["code"] for offre in meta["offres"]] == ["O051", "O084", "O248"]
    assert meta["offres"][0]["titre"] == "Data Scientist Lyon"
    assert meta["offres"][2]["url"] == ""
    assert meta["sources"] == []


def test_n3_flux_conserve_les_offres(tmp_path: Path) -> None:
    ctx = _contexte(tmp_path, {"O051": _offre("O051", url="https://a.example/51")})
    client = FauxClientFlux([{"texte": "Offre O051 retenue."}])
    evenements = list(repondre_en_flux(3, client, "Offres data à Lyon", ctx=ctx))
    reponse = evenements[-1]["reponse"]
    assert reponse.niveau == 3
    assert [offre["code"] for offre in reponse.offres] == ["O051"]


def test_meta_sans_offres_et_normalisation_url() -> None:
    n0 = infos_reponse(ReponseRAG(demande="q", niveau=0, reponse="ok"), "", [], "")
    assert n0["offres"] == []
    n1 = infos_reponse(
        ReponseRAG(demande="q", niveau=1, reponse="ok", passages=["O001§1"]),
        "",
        [],
        "",
    )
    assert n1["offres"] == []
    assert infos_reponse(None)["offres"] == []

    reponse = ReponseRAG(
        demande="q",
        niveau=2,
        reponse="ok",
        offres=[
            {
                "code": "O084",
                "titre": "Data",
                "url": "javascript:alert(1)",
                "source": "jooble",
            }
        ],
    )
    meta = infos_reponse(reponse)
    assert meta["offres"][0]["url"] == ""
    assert meta["offres"][0]["source_label"] == "jooble"
