from __future__ import annotations

import hashlib
import json
import os
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from docx import Document
from fastapi.testclient import TestClient

from src.agent.loop import Trace
from src.agent.tools import (
    OUTILS,
    OUTILS_IRREVERSIBLES,
    OUTILS_PAR_NOM,
    ContexteAgent,
    adapter_cv,
    lire_lettre,
    modifier_cv,
    modifier_lettre,
    outils_pour,
    proposer_patchs_lettre,
    rediger_lettre,
    verifier_lettre,
)
from src.api import server
from src.config import settings
from src.documents import (
    BlocLettre,
    DocumentLettre,
    compter_mots_lettre,
    ecrire_document_lettre,
    lettre_vers_markdown,
    lire_document_cv,
    lire_document_lettre,
    rendre_lettre_docx,
)
from src.levels import streaming
from src.levels.n3 import Niveau3
from src.levels.streaming import repondre_en_flux
from src.llm.client import EvenementFlux, LLMResult
from src.schemas import CVProfil, Offre, PassageDoc, ReponseRAG


def _offre(code: str = "O001") -> Offre:
    return Offre(
        id=f"jooble:{code}",
        source="jooble",
        source_id=code,
        titre="Alternance Data Analyst",
        entreprise="TestCorp",
        ville="Paris",
        contrat="Alternance",
        description="Python, SQL, data analyse.",
    )


def _passages(code: str = "O001") -> list[PassageDoc]:
    return [
        PassageDoc(
            id="CV§1",
            doc_id="cv",
            doc_type="cv",
            section="Compétences",
            numero=1,
            texte="Python, SQL.",
        ),
        PassageDoc(
            id=f"{code}§1",
            doc_id=code,
            doc_type="offre",
            offre_id=code,
            section="Description",
            numero=1,
            texte="Alternance data analyst Python SQL.",
        ),
    ]


def _contexte(
    tmp_path: Path,
    *,
    client: Any = None,
    template_cv: str = "ats",
    template_lettre: str = "classique",
    cv_markdown: str | None = None,
) -> ContexteAgent:
    return ContexteAgent(
        offres={"O001": _offre()},
        passages=_passages(),
        profil=CVProfil(nom="Camille Martin", competences=["python", "sql"]),
        client=client,
        suivi_path=tmp_path / "suivi.xlsx",
        sortie_dir=tmp_path / "out",
        date_reference=date(2026, 12, 3),
        cv_markdown=cv_markdown,
        template_cv=template_cv,
        template_lettre=template_lettre,
    )


def _resultat(
    texte: str,
    *,
    tool_calls: list[dict[str, Any]] | None = None,
) -> LLMResult:
    message: dict[str, Any] = {"role": "assistant", "content": texte}
    if tool_calls:
        message["tool_calls"] = tool_calls
    raison = "tool_calls" if tool_calls else "stop"
    raw = {
        "choices": [{"message": message, "finish_reason": raison}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }
    return LLMResult(
        text=texte.strip(),
        raw=raw,
        model="faux-modele",
        tokens_in=10,
        tokens_out=5,
        cost_usd=0.001,
        allowance_usd=0.0005,
        latency_s=0.1,
        finish_reason=raison,
        tool_calls=tool_calls or [],
    )


class FauxClient:
    def __init__(
        self,
        chat_reponses: list[Any] | None = None,
        flux_reponses: list[dict[str, Any]] | None = None,
    ) -> None:
        self.chat_reponses = list(chat_reponses or ["Réponse."])
        self.flux_reponses = list(flux_reponses or [])
        self.chat_appels: list[dict[str, Any]] = []
        self.flux_appels: list[dict[str, Any]] = []

    def chat(self, messages: Any, **kwargs: Any) -> Any:
        self.chat_appels.append({"messages": messages, "kwargs": kwargs})
        if not self.chat_reponses:
            raise RuntimeError("plus de réponse chat scriptée")
        reponse = (
            self.chat_reponses.pop(0)
            if len(self.chat_reponses) > 1
            else self.chat_reponses[0]
        )
        if isinstance(reponse, Exception):
            raise reponse
        return SimpleNamespace(text=reponse, finish_reason="stop")

    def chat_stream(self, messages: Any, **kwargs: Any):
        self.flux_appels.append({"messages": messages, "kwargs": kwargs})
        spec = self.flux_reponses.pop(0)
        texte = spec.get("texte", "")
        if texte:
            yield EvenementFlux(type="texte", texte=texte)
        yield EvenementFlux(
            type="fin",
            resultat=_resultat(texte, tool_calls=spec.get("tool_calls")),
        )


def _ecrire_lettre(
    ctx: ContexteAgent,
    blocs: list[tuple[str, str]],
    *,
    code: str = "O001",
    template: str | None = None,
    version: int = 1,
) -> DocumentLettre:
    doc = DocumentLettre(
        offre_id=code,
        titre_offre="Alternance Data Analyst",
        template=template or ctx.template_lettre,
        version=version,
        blocs=[
            BlocLettre(id=f"B{index}", type=typ, texte=texte)
            for index, (typ, texte) in enumerate(blocs, start=1)
        ],
    )
    dossier = ctx.sortie_dir / "lettres"
    dossier.mkdir(parents=True, exist_ok=True)
    ecrire_document_lettre(doc, dossier / f"{code}_lettre.json")
    (dossier / f"{code}_lettre.md").write_text(
        lettre_vers_markdown(doc), encoding="utf-8"
    )
    rendre_lettre_docx(doc, doc.template, dossier / f"{code}_lettre.docx")
    return doc


def _texte_docx(chemin: Path) -> str:
    return "\n".join(p.text for p in Document(str(chemin)).paragraphs)


def _hash(chemin: Path) -> str:
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


class FauxNiveau2:
    def __init__(self, client: Any, ctx: Any) -> None:
        self.agent = SimpleNamespace(last_trace=Trace(lettres=["O001"]))

    def repondre(self, demande: str) -> ReponseRAG:
        return ReponseRAG(
            demande=demande,
            niveau=2,
            reponse="Lettre prête.",
            artefacts=["lettre"],
        )


def test_n3_patch_cible_corrige_sans_redaction_complete(tmp_path: Path) -> None:
    patch_llm = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B2",
                    "ancien": "Je maîtrise Python.",
                    "nouveau": "Je maîtrise Python [CV§1].",
                }
            ]
        }
    )
    client = FauxClient([patch_llm])
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [
            ("introduction", "Madame, Monsieur, je candidate [O001§1]."),
            ("corps", "Je maîtrise Python."),
        ],
    )
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["affirmation non sourcée"],
                "problemes_localises": [
                    {"bloc_id": "B2", "citation": None, "message": "affirmation non sourcée"}
                ],
            },
            {"verdict": "ok", "problemes": [], "problemes_localises": []},
        ]
    )
    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2),
        patch(
            "src.levels.n3.verifier_lettre",
            side_effect=lambda context, offre: next(verifications),
        ),
        patch("src.levels.n3.rediger_lettre") as rediger,
    ):
        reponse = Niveau3(client, ctx).repondre("Rédige une lettre pour O001.")

    rediger.assert_not_called()
    json_path = ctx.sortie_dir / "lettres" / "O001_lettre.json"
    doc = lire_document_lettre(json_path)
    assert doc.version == 2
    assert "[CV§1]" in doc.blocs[1].texte
    md_path = ctx.sortie_dir / "lettres" / "O001_lettre.md"
    assert "[CV§1]" in md_path.read_text(encoding="utf-8")
    docx_path = ctx.sortie_dir / "lettres" / "O001_lettre.docx"
    assert "Je maîtrise Python [CV§1]." in _texte_docx(docx_path)
    archive = ctx.sortie_dir / "lettres" / "versions" / "O001_lettre_v1.json"
    assert archive.exists()
    assert lire_document_lettre(archive).version == 1
    assert reponse.corrections_appliquees == 1
    assert "rapport_verification" in reponse.artefacts
    assert reponse.reponse.endswith(
        "Vérification après correction (O001) : ok."
    )


def test_streaming_n3_patch_cible_emet_evenements_et_pas_de_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lettre_texte = (
        "Madame, Monsieur,\n\n"
        "Je candidate chez vous [O001§1].\n\n"
        "Je maîtrise Python.\n\n"
        "Cordialement"
    )
    patch_llm = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B3",
                    "ancien": "Je maîtrise Python.",
                    "nouveau": "Je maîtrise Python [CV§1].",
                }
            ]
        }
    )
    appel = {
        "id": "call_lettre",
        "type": "function",
        "function": {
            "name": "rediger_lettre",
            "arguments": json.dumps({"offre_id": "O001"}),
        },
    }
    client = FauxClient(
        chat_reponses=[lettre_texte, patch_llm],
        flux_reponses=[
            {"texte": "", "tool_calls": [appel]},
            {"texte": "Lettre prête."},
        ],
    )
    ctx = _contexte(tmp_path, client=client)
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["affirmation non sourcée"],
                "problemes_localises": [
                    {"bloc_id": "B3", "citation": None, "message": "affirmation non sourcée"}
                ],
            },
            {"verdict": "ok", "problemes": [], "problemes_localises": []},
        ]
    )

    def faux_verifier(context: Any, offre: str) -> dict[str, Any]:
        return next(verifications)

    def interdit(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise AssertionError("rediger_lettre ne doit pas être appelé en fallback")

    monkeypatch.setattr(streaming, "verifier_lettre", faux_verifier)
    monkeypatch.setattr(streaming, "rediger_lettre", interdit)

    evenements = list(
        repondre_en_flux(3, client, "Rédige une lettre pour O001.", ctx=ctx, max_steps=4)
    )
    outil = [e for e in evenements if e["type"] == "outil"]
    noms = [e["nom"] for e in outil]
    assert "modifier_lettre" in noms
    idx = noms.index("modifier_lettre")
    assert outil[idx]["statut"] == "debut"
    assert outil[idx + 1]["nom"] == "modifier_lettre"
    assert outil[idx + 1]["statut"] == "ok"
    statuts = [e["texte"] for e in evenements if e["type"] == "statut"]
    assert "Correction ciblée de la lettre O001…" in statuts
    assert "Correction de la lettre O001…" not in statuts
    assert len(client.chat_appels) == 2
    doc = lire_document_lettre(ctx.sortie_dir / "lettres" / "O001_lettre.json")
    assert doc.version == 2
    assert "[CV§1]" in doc.blocs[2].texte
    reponse = evenements[-1]["reponse"]
    assert reponse.corrections_appliquees == 1
    assert reponse.reponse.endswith(
        "Vérification après correction (O001) : ok."
    )
    assert reponse.outils_appeles == ["rediger_lettre"]


def test_n3_patch_degrade_restaure_et_fallback(tmp_path: Path) -> None:
    patch_llm = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B2",
                    "ancien": "alpha",
                    "nouveau": "beta",
                }
            ]
        }
    )
    client = FauxClient([patch_llm])
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
    )
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["probleme initial"],
                "problemes_localises": [{"message": "probleme initial"}],
            },
            {
                "verdict": "corriger",
                "problemes": ["p1", "p2"],
                "problemes_localises": [{"message": "p1"}, {"message": "p2"}],
            },
            {"verdict": "ok", "problemes": [], "problemes_localises": []},
        ]
    )
    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2),
        patch(
            "src.levels.n3.verifier_lettre",
            side_effect=lambda context, offre: next(verifications),
        ),
        patch("src.levels.n3.rediger_lettre", return_value={}) as rediger,
    ):
        reponse = Niveau3(client, ctx).repondre("Rédige une lettre pour O001.")

    rediger.assert_called_once()
    consignes = rediger.call_args.kwargs.get("consignes", "")
    assert "probleme initial" in consignes
    doc = lire_document_lettre(ctx.sortie_dir / "lettres" / "O001_lettre.json")
    assert doc.version == 1
    assert doc.blocs[1].texte == "alpha"
    md = (ctx.sortie_dir / "lettres" / "O001_lettre.md").read_text(encoding="utf-8")
    assert "alpha" in md and "beta" not in md
    assert "beta" not in _texte_docx(ctx.sortie_dir / "lettres" / "O001_lettre.docx")
    assert reponse.corrections_appliquees == 1
    assert reponse.reponse.endswith(
        "Vérification après correction (O001) : ok."
    )


def test_n3_operations_invalides_aucune_modification_et_fallback(tmp_path: Path) -> None:
    client = FauxClient(
        [json.dumps({"operations": [{"op": "supprimer_bloc", "bloc_id": "B404"}]})]
    )
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
    )
    json_path = ctx.sortie_dir / "lettres" / "O001_lettre.json"
    md_path = ctx.sortie_dir / "lettres" / "O001_lettre.md"
    docx_path = ctx.sortie_dir / "lettres" / "O001_lettre.docx"
    avant = {p: _hash(p) for p in (json_path, md_path, docx_path)}
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["probleme"],
                "problemes_localises": [{"message": "probleme"}],
            },
            {"verdict": "ok", "problemes": [], "problemes_localises": []},
        ]
    )
    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2),
        patch(
            "src.levels.n3.verifier_lettre",
            side_effect=lambda context, offre: next(verifications),
        ),
        patch("src.levels.n3.rediger_lettre", return_value={}) as rediger,
    ):
        Niveau3(client, ctx).repondre("Rédige une lettre pour O001.")

    rediger.assert_called_once()
    assert len(client.chat_appels) == 1
    assert all(_hash(p) == avant[p] for p in avant)
    assert not (ctx.sortie_dir / "lettres" / "versions").exists()


def test_proposer_patchs_erreur_client_retourne_vide(tmp_path: Path) -> None:
    ctx = _contexte(tmp_path, client=FauxClient([RuntimeError("panne")]))
    _ecrire_lettre(ctx, [("introduction", "Madame [O001§1].")])
    assert proposer_patchs_lettre(object(), "O001")["operations"] == []
    resultat = proposer_patchs_lettre(ctx, "O001", [{"message": "x"}], [])
    assert resultat["operations"] == []
    assert "panne" in resultat["erreur"]


def test_n3_borne_max_passes_patch(tmp_path: Path) -> None:
    patch_1 = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B2",
                    "ancien": "alpha",
                    "nouveau": "beta",
                }
            ]
        }
    )
    patch_2 = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B2",
                    "ancien": "beta",
                    "nouveau": "gamma",
                }
            ]
        }
    )
    client = FauxClient([patch_1, patch_2])
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
    )
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["p1", "p2", "p3"],
                "problemes_localises": [{"message": "p1"}, {"message": "p2"}, {"message": "p3"}],
            },
            {
                "verdict": "corriger",
                "problemes": ["p1", "p2"],
                "problemes_localises": [{"message": "p1"}, {"message": "p2"}],
            },
            {
                "verdict": "corriger",
                "problemes": ["p1"],
                "problemes_localises": [{"message": "p1"}],
            },
            {"verdict": "corriger", "problemes": ["p1", "p2"]},
        ]
    )
    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2),
        patch(
            "src.levels.n3.verifier_lettre",
            side_effect=lambda context, offre: next(verifications),
        ),
        patch("src.levels.n3.rediger_lettre", return_value={}) as rediger,
    ):
        reponse = Niveau3(client, ctx).repondre("Rédige une lettre pour O001.")

    assert len(client.chat_appels) == 2
    assert rediger.call_count == 1
    doc = lire_document_lettre(ctx.sortie_dir / "lettres" / "O001_lettre.json")
    assert doc.version == 3
    assert doc.blocs[1].texte == "gamma"
    assert reponse.corrections_appliquees == 1
    assert reponse.reponse.endswith(
        "Vérification après correction (O001) : corriger."
    )


def test_modifier_lettre_atomique_versions_et_lire_lettre(tmp_path: Path) -> None:
    ctx = _contexte(tmp_path)
    dossier = ctx.sortie_dir / "lettres"
    assert modifier_lettre(ctx, "O001", [])["erreur"] == (
        "Aucune lettre pour O001 : appelle rediger_lettre d'abord."
    )
    assert lire_lettre(ctx, "O001")["erreur"] == (
        "Aucune lettre pour O001 : appelle rediger_lettre d'abord."
    )
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
    )
    json_path = dossier / "O001_lettre.json"
    md_path = dossier / "O001_lettre.md"
    docx_path = dossier / "O001_lettre.docx"
    avant = {p: _hash(p) for p in (json_path, md_path, docx_path)}

    echec = modifier_lettre(
        ctx, "O001", [{"op": "remplacer_texte", "bloc_id": "B2", "ancien": "absent", "nouveau": "x"}]
    )
    assert echec["rollback"] is True
    assert "introuvable" in echec["erreur"]
    assert all(_hash(p) == avant[p] for p in avant)
    assert not (dossier / "versions").exists()

    resultat = modifier_lettre(
        ctx,
        "O001",
        [{"op": "remplacer_texte", "bloc_id": "B2", "ancien": "alpha", "nouveau": "beta"}],
    )
    assert resultat["version"] == 2
    assert resultat["artefacts"] == ["lettre"]
    assert resultat["journal"]
    assert (dossier / "versions" / "O001_lettre_v1.json").exists()
    assert "beta" in resultat["lettre"]
    assert "beta" in md_path.read_text(encoding="utf-8")
    assert "beta" in _texte_docx(docx_path)
    lu = lire_lettre(ctx, "O001")
    assert lu["version"] == 2
    assert lu["blocs"][1]["texte"] == "beta"
    assert lu["json"] == str(json_path)
    assert "artefacts" not in lu

    resultat2 = modifier_lettre(
        ctx,
        "O001",
        [{"op": "remplacer_texte", "bloc_id": "B2", "ancien": "beta", "nouveau": "gamma"}],
    )
    assert resultat2["version"] == 3
    archive_v2 = lire_document_lettre(dossier / "versions" / "O001_lettre_v2.json")
    assert archive_v2.version == 2
    assert archive_v2.blocs[1].texte == "beta"
    assert lire_document_lettre(json_path).blocs[1].texte == "gamma"


def test_lire_lettre_et_verifier_repli_markdown(tmp_path: Path) -> None:
    client = FauxClient([json.dumps({"verdict": "ok", "problemes": []})])
    ctx = _contexte(tmp_path, client=client)
    doc = _ecrire_lettre(
        ctx,
        [
            ("introduction", "Madame, Monsieur [O001§1]."),
            ("corps", "Je maîtrise Python [O999§1]."),
        ],
    )
    (ctx.sortie_dir / "lettres" / "O001_lettre.json").unlink()
    lu = lire_lettre(ctx, "O001")
    assert lu["json"] is None
    assert lu["nb_mots"] == compter_mots_lettre(doc)
    verification = verifier_lettre(ctx, "O001")
    assert verification["verdict"] == "corriger"
    localises = verification["problemes_localises"]
    assert localises == [
        {
            "bloc_id": "B2",
            "citation": "[O999§1]",
            "message": "citation inconnue : O999§1",
        }
    ]
    assert any(
        "B2" in probleme and "[O999§1]" in probleme
        for probleme in verification["problemes"]
    )


def test_verifier_lettre_localise_problemes_llm(tmp_path: Path) -> None:
    reponse_llm = json.dumps(
        {
            "verdict": "corriger",
            "problemes": [
                "B2 [O001§1] affirmation trop forte",
                {"bloc_id": "B1", "citation": "CV§1", "message": "citation faible"},
                {"message": "probleme sans localisation"},
            ],
        }
    )
    client = FauxClient([reponse_llm])
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [
            ("introduction", "Madame, Monsieur [O001§1]."),
            ("corps", "Je maîtrise Python [CV§1]."),
        ],
    )
    verification = verifier_lettre(ctx, "O001")
    localises = verification["problemes_localises"]
    assert localises[0] == {
        "bloc_id": "B2",
        "citation": "[O001§1]",
        "message": "B2 [O001§1] affirmation trop forte",
    }
    assert localises[1] == {
        "bloc_id": "B1",
        "citation": "[CV§1]",
        "message": "citation faible",
    }
    assert localises[2] == {
        "bloc_id": None,
        "citation": None,
        "message": "probleme sans localisation",
    }
    assert any("B2" in p and "[O001§1]" in p for p in verification["problemes"])
    assert "probleme sans localisation" in verification["problemes"]
    assert (ctx.sortie_dir / "lettres" / "O001_verification.md").exists()


CV_TEST = """# CV - Camille Martin

## Contacts

CAMILLE MARTIN
Data Analyst Junior
camille@example.com

## Compétences

Python : analyse de données
SQL : requêtes

## Expériences professionnelles

Stage data, Acme, 2025
"""


@pytest.mark.parametrize("template", ["moderne", "compact"])
def test_adapter_cv_json_et_docx_par_template(tmp_path: Path, template: str) -> None:
    ctx = _contexte(tmp_path, template_cv=template, cv_markdown=CV_TEST)
    resultat = adapter_cv(ctx, "O001")
    json_path = Path(resultat["json"])
    docx_path = Path(resultat["docx"])
    assert resultat["artefacts"] == ["cv_adapte"]
    assert json_path == ctx.sortie_dir / "cv" / "O001_cv.json"
    assert docx_path == ctx.sortie_dir / "cv" / "O001_cv_adapte.docx"
    assert json_path.exists() and docx_path.exists()
    doc_cv = lire_document_cv(json_path)
    assert doc_cv.modules
    assert doc_cv.titre == "Camille Martin - CV adapté"
    texte = _texte_docx(docx_path)
    assert "Camille Martin - CV adapté" in texte
    assert "Python" in texte and "SQL" in texte
    assert "Mathis Bretonne" not in texte


def test_modifier_cv_absent_rollback_et_versions(tmp_path: Path) -> None:
    ctx = _contexte(tmp_path, template_cv="moderne", cv_markdown=CV_TEST)
    absent = modifier_cv(ctx, "O001", [{"op": "modifier_titre", "titre": "X"}])
    assert absent["erreur"] == "CV structuré absent : appelle adapter_cv d'abord."
    assert not (ctx.sortie_dir / "cv").exists()

    resultat = adapter_cv(ctx, "O001")
    json_path = Path(resultat["json"])
    docx_path = Path(resultat["docx"])
    avant = _hash(json_path)
    echec = modifier_cv(
        ctx, "O001", [{"op": "modifier_element", "module_id": "absent", "element_id": "x", "champs": {"titre": "y"}}]
    )
    assert echec["rollback"] is True
    assert _hash(json_path) == avant
    assert not (ctx.sortie_dir / "cv" / "versions").exists()

    modif = modifier_cv(
        ctx, "O001", [{"op": "modifier_titre", "titre": "CV ciblé data"}]
    )
    assert modif["version"] == 2
    assert modif["artefacts"] == ["cv_adapte"]
    assert modif["journal"]
    assert lire_document_cv(json_path).titre == "CV ciblé data"
    assert "CV ciblé data" in _texte_docx(docx_path)
    archive_v1 = ctx.sortie_dir / "cv" / "versions" / "O001_cv_v1.json"
    assert archive_v1.exists()
    assert lire_document_cv(archive_v1).titre == "Camille Martin - CV adapté"

    modif2 = modifier_cv(
        ctx, "O001", [{"op": "modifier_titre", "titre": "CV ciblé 2"}]
    )
    assert modif2["version"] == 3
    assert (ctx.sortie_dir / "cv" / "versions" / "O001_cv_v2.json").exists()


@pytest.mark.parametrize("template", ["classique", "moderne", "compact"])
def test_rediger_lettre_produit_json_md_docx(tmp_path: Path, template: str) -> None:
    lettre_texte = (
        "Madame, Monsieur,\n\n"
        "Je candidate pour l'alternance data [O001§1].\n\n"
        "Cordialement"
    )
    ctx = _contexte(tmp_path, client=FauxClient([lettre_texte]), template_lettre=template)
    resultat = rediger_lettre(ctx, "O001")
    json_path = Path(resultat["json"])
    docx_path = Path(resultat["docx"])
    md_path = Path(resultat["chemin"])
    assert resultat["artefacts"] == ["lettre"]
    assert resultat["lettre"] == lettre_texte
    assert json_path.exists() and md_path.exists() and docx_path.exists()
    doc = lire_document_lettre(json_path)
    assert doc.template == template
    assert doc.blocs
    assert resultat["nb_mots"] == compter_mots_lettre(doc)
    assert "Je candidate pour l'alternance data" in _texte_docx(docx_path)


def test_outils_exposes_et_resumes(tmp_path: Path) -> None:
    nouveaux = {"lire_lettre", "modifier_lettre", "modifier_cv"}
    noms = [outil["function"]["name"] for outil in OUTILS]
    for nom in nouveaux:
        assert nom in noms
        assert nom in OUTILS_PAR_NOM
        assert callable(OUTILS_PAR_NOM[nom])
    for repli in (True, False):
        outils = outils_pour(repli)
        noms_mode = [outil["function"]["name"] for outil in outils]
        for nom in nouveaux:
            assert nom in noms_mode
        for outil in outils:
            fonction = outil["function"]
            assert outil["type"] == "function"
            assert isinstance(fonction["description"], str) and fonction["description"]
            params = fonction["parameters"]
            assert params["type"] == "object"
            assert isinstance(params.get("properties"), dict)
            assert all(req in params["properties"] for req in params.get("required", []))
    assert OUTILS_IRREVERSIBLES == {"mettre_a_jour_suivi"}
    assert "Lecture de la lettre O001" in streaming._resume_debut(
        "lire_lettre", {"offre_id": "O001"}
    )
    assert "2 opération(s)" in streaming._resume_debut(
        "modifier_lettre", {"offre_id": "O001", "operations": [{}, {}]}
    )
    assert "Modification ciblée du CV pour O001" in streaming._resume_debut(
        "modifier_cv", {"offre_id": "O001"}
    )
    assert "version 2" in streaming._resume_fin(
        "modifier_lettre", {"offre_id": "O001", "version": 2, "journal": ["a"]}
    )
    assert "version 3" in streaming._resume_fin(
        "modifier_cv", {"offre_id": "O001", "version": 3, "journal": ["a", "b"]}
    )
    assert "mot(s)" in streaming._resume_fin(
        "lire_lettre", {"offre_id": "O001", "nb_mots": 280, "blocs": [{}]}
    )


class FakeRessources:
    def __init__(self) -> None:
        self.offres = {"O001": _offre()}
        self.passages: list[Any] = []
        self.profil = CVProfil(nom="Test")
        self.client = object()
        self.retriever_base = SimpleNamespace(nom="base")

    def retriever_pour_cv(self, markdown: str) -> Any:
        return SimpleNamespace(nom="cv")


def test_api_valide_et_transmet_templates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for nom in (
        "JOBPILOT_UI_USER",
        "JOBPILOT_UI_PASSWORD",
        "JOBPILOT_SESSION_SECRET",
        "JOBPILOT_COOKIE_SECURE",
        "JOBPILOT_FRONTEND_DIST",
    ):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setattr(server, "RACINE_SORTIE", tmp_path)
    monkeypatch.setattr(server, "charger_ressources", lambda: FakeRessources())
    recus: list[dict[str, Any]] = []

    def faux_executer_tour(**kwargs: Any):
        recus.append(kwargs)
        yield {
            "etat": etat,
            "conv_id": "c_1",
            "messages": [],
            "activite": "",
            "termine": True,
            "reponse_finale": None,
            "footer": "",
            "erreur": "",
            "fichiers_modifies": [],
            "message_final": "",
        }

    from src.ui import etat as E

    etat = E.normaliser_etat(None)
    monkeypatch.setattr(server, "executer_tour", faux_executer_tour)
    client = TestClient(server.create_app())
    reponse = client.post(
        "/api/chat",
        json={
            "question": "Bonjour",
            "niveau": 2,
            "template_cv": "moderne",
            "template_lettre": " Compact ",
        },
    )
    assert reponse.status_code == 200
    assert recus[-1]["template_cv"] == "moderne"
    assert recus[-1]["template_lettre"] == "compact"

    reponse2 = client.post(
        "/api/chat",
        json={
            "question": "Bonjour",
            "niveau": 2,
            "template_cv": "invalide",
            "template_lettre": 123,
        },
    )
    assert reponse2.status_code == 200
    assert recus[-1]["template_cv"] == "ats"
    assert recus[-1]["template_lettre"] == "classique"

    reponse3 = client.post("/api/chat", json={"question": "Bonjour", "niveau": 2})
    assert reponse3.status_code == 200
    assert recus[-1]["template_cv"] == "ats"
    assert recus[-1]["template_lettre"] == "classique"


def test_executer_tour_transmet_templates_au_contexte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vus: dict[str, Any] = {}

    def faux_flux(niveau: int, client: Any, question: str, *, ctx: Any = None, **kwargs: Any):
        vus["ctx"] = ctx
        yield {
            "type": "fin",
            "reponse": ReponseRAG(
                demande=question,
                niveau=niveau,
                reponse="Bonjour",
                passages=[],
                citations=[],
            ),
        }

    monkeypatch.setattr(streaming, "repondre_en_flux", faux_flux)
    from src.ui import etat as E
    from src.ui.chat import executer_tour

    mises = list(
        executer_tour(
            etat=E.normaliser_etat(None),
            question="Bonjour",
            niveau=2,
            ressources=FakeRessources(),
            racine_sortie=tmp_path,
            template_cv="Compact",
            template_lettre="moderne",
        )
    )
    assert mises[-1]["termine"] is True
    assert vus["ctx"].template_cv == "compact"
    assert vus["ctx"].template_lettre == "moderne"


def test_parametres_rediger_lettre_non_regression(tmp_path: Path) -> None:
    assert settings.max_tokens_letter > 0
    ctx = _contexte(tmp_path, client=FauxClient(["Madame, Monsieur [O001§1]."]))
    resultat = rediger_lettre(ctx, "O001")
    assert resultat["citations"] == ["O001§1"]
    assert resultat["tronquee"] is False


def _instantanee(dossier: Path) -> dict[str, str]:
    resultat: dict[str, str] = {}
    if dossier.exists():
        for chemin in sorted(dossier.rglob("*")):
            if chemin.is_file():
                resultat[str(chemin.relative_to(dossier))] = _hash(chemin)
    return resultat


class FauxNiveau2Alias(FauxNiveau2):
    def __init__(self, client: Any, ctx: Any) -> None:
        self.agent = SimpleNamespace(last_trace=Trace(lettres=["jooble:O001"]))


def test_n3_alias_resout_code_pour_snapshot_et_restauration(tmp_path: Path) -> None:
    patch_llm = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B2",
                    "ancien": "alpha",
                    "nouveau": "beta",
                }
            ]
        }
    )
    client = FauxClient([patch_llm])
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
    )
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["p initial"],
                "problemes_localises": [{"message": "p initial"}],
            },
            {
                "verdict": "corriger",
                "problemes": ["p1", "p2"],
                "problemes_localises": [{"message": "p1"}, {"message": "p2"}],
            },
            {"verdict": "ok", "problemes": [], "problemes_localises": []},
        ]
    )
    appels_verif: list[str] = []

    def faux_verifier(context: Any, offre: str) -> dict[str, Any]:
        appels_verif.append(offre)
        return next(verifications)

    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2Alias),
        patch("src.levels.n3.verifier_lettre", side_effect=faux_verifier),
        patch("src.levels.n3.rediger_lettre", return_value={}) as rediger,
    ):
        reponse = Niveau3(client, ctx).repondre("Rédige une lettre pour jooble:O001.")

    rediger.assert_called_once()
    assert "p initial" in rediger.call_args.kwargs.get("consignes", "")
    assert appels_verif == ["O001", "O001", "O001"]
    dossier = ctx.sortie_dir / "lettres"
    doc = lire_document_lettre(dossier / "O001_lettre.json")
    assert doc.version == 1
    assert doc.blocs[1].texte == "alpha"
    md = (dossier / "O001_lettre.md").read_text(encoding="utf-8")
    assert "alpha" in md and "beta" not in md
    assert "alpha" in _texte_docx(dossier / "O001_lettre.docx")
    assert "beta" not in _texte_docx(dossier / "O001_lettre.docx")
    assert reponse.reponse.endswith(
        "Vérification après correction (jooble:O001) : ok."
    )


def test_n3_verification_en_erreur_ne_remplace_pas_best(tmp_path: Path) -> None:
    patch_llm = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B2",
                    "ancien": "alpha",
                    "nouveau": "beta",
                }
            ]
        }
    )
    client = FauxClient([patch_llm])
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
    )
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["p initial"],
                "problemes_localises": [{"message": "p initial"}],
            },
            {"erreur": "verifier en panne"},
            {"erreur": "verifier en panne"},
        ]
    )
    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2),
        patch(
            "src.levels.n3.verifier_lettre",
            side_effect=lambda context, offre: next(verifications),
        ),
        patch("src.levels.n3.rediger_lettre", return_value={}) as rediger,
    ):
        reponse = Niveau3(client, ctx).repondre("Rédige une lettre pour O001.")

    rediger.assert_called_once()
    dossier = ctx.sortie_dir / "lettres"
    doc = lire_document_lettre(dossier / "O001_lettre.json")
    assert doc.version == 1
    assert doc.blocs[1].texte == "alpha"
    md = (dossier / "O001_lettre.md").read_text(encoding="utf-8")
    assert "alpha" in md and "beta" not in md
    assert "alpha" in _texte_docx(dossier / "O001_lettre.docx")
    assert "beta" not in _texte_docx(dossier / "O001_lettre.docx")
    assert reponse.reponse.endswith(
        "Vérification après correction (O001) : corriger."
    )
    assert "indetermine" not in reponse.reponse


def test_n3_patch_qualite_egale_restaure_best(tmp_path: Path) -> None:
    patch_llm = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B2",
                    "ancien": "alpha",
                    "nouveau": "beta",
                }
            ]
        }
    )
    client = FauxClient([patch_llm])
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
    )
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["p"],
                "problemes_localises": [{"message": "p"}],
            },
            {
                "verdict": "corriger",
                "problemes": ["p"],
                "problemes_localises": [{"message": "p"}],
            },
            {"verdict": "ok", "problemes": [], "problemes_localises": []},
        ]
    )
    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2),
        patch(
            "src.levels.n3.verifier_lettre",
            side_effect=lambda context, offre: next(verifications),
        ),
        patch("src.levels.n3.rediger_lettre", return_value={}) as rediger,
    ):
        reponse = Niveau3(client, ctx).repondre("Rédige une lettre pour O001.")

    rediger.assert_called_once()
    dossier = ctx.sortie_dir / "lettres"
    doc = lire_document_lettre(dossier / "O001_lettre.json")
    assert doc.version == 1
    assert doc.blocs[1].texte == "alpha"
    assert "alpha" in (dossier / "O001_lettre.md").read_text(encoding="utf-8")
    assert "beta" not in (dossier / "O001_lettre.md").read_text(encoding="utf-8")
    assert "alpha" in _texte_docx(dossier / "O001_lettre.docx")
    assert reponse.reponse.endswith(
        "Vérification après correction (O001) : ok."
    )


def test_n3_fallback_qualite_egale_restaure_best_version_superieure(
    tmp_path: Path,
) -> None:
    patch_llm = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B2",
                    "ancien": "alpha",
                    "nouveau": "beta",
                }
            ]
        }
    )
    client = FauxClient([patch_llm, "pas de patch"])
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
    )
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["p1", "p2"],
                "problemes_localises": [{"message": "p1"}, {"message": "p2"}],
            },
            {
                "verdict": "corriger",
                "problemes": ["p1"],
                "problemes_localises": [{"message": "p1"}],
            },
            {
                "verdict": "corriger",
                "problemes": ["p1"],
                "problemes_localises": [{"message": "p1"}],
            },
        ]
    )

    def rediger_gamma(context: Any, offre: str, consignes: str = "") -> dict[str, Any]:
        _ecrire_lettre(
            context,
            [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "gamma")],
            version=1,
        )
        return {"artefacts": ["lettre"], "offre_id": "O001"}

    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2),
        patch(
            "src.levels.n3.verifier_lettre",
            side_effect=lambda context, offre: next(verifications),
        ),
        patch("src.levels.n3.rediger_lettre", side_effect=rediger_gamma) as rediger,
    ):
        reponse = Niveau3(client, ctx).repondre("Rédige une lettre pour O001.")

    rediger.assert_called_once()
    dossier = ctx.sortie_dir / "lettres"
    doc = lire_document_lettre(dossier / "O001_lettre.json")
    assert doc.version == 2
    assert doc.blocs[1].texte == "beta"
    md = (dossier / "O001_lettre.md").read_text(encoding="utf-8")
    assert "beta" in md and "gamma" not in md
    texte_docx = _texte_docx(dossier / "O001_lettre.docx")
    assert "beta" in texte_docx and "gamma" not in texte_docx
    assert reponse.reponse.endswith(
        "Vérification après correction (O001) : corriger."
    )


def test_archives_lettre_uniques_apres_fallback_et_modification(
    tmp_path: Path,
) -> None:
    patch_llm = json.dumps(
        {
            "operations": [
                {
                    "op": "remplacer_texte",
                    "bloc_id": "B2",
                    "ancien": "alpha",
                    "nouveau": "beta",
                }
            ]
        }
    )
    client = FauxClient([patch_llm])
    ctx = _contexte(tmp_path, client=client)
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
    )
    verifications = iter(
        [
            {
                "verdict": "corriger",
                "problemes": ["p initial"],
                "problemes_localises": [{"message": "p initial"}],
            },
            {
                "verdict": "corriger",
                "problemes": ["p1", "p2"],
                "problemes_localises": [{"message": "p1"}, {"message": "p2"}],
            },
            {"verdict": "ok", "problemes": [], "problemes_localises": []},
        ]
    )

    def rediger_gamma(context: Any, offre: str, consignes: str = "") -> dict[str, Any]:
        _ecrire_lettre(
            context,
            [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "gamma")],
            version=1,
        )
        return {"artefacts": ["lettre"], "offre_id": "O001"}

    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2),
        patch(
            "src.levels.n3.verifier_lettre",
            side_effect=lambda context, offre: next(verifications),
        ),
        patch("src.levels.n3.rediger_lettre", side_effect=rediger_gamma),
    ):
        Niveau3(client, ctx).repondre("Rédige une lettre pour O001.")

    dossier = ctx.sortie_dir / "lettres"
    assert lire_document_lettre(dossier / "O001_lettre.json").blocs[1].texte == "gamma"
    resultat = modifier_lettre(
        ctx,
        "O001",
        [
            {
                "op": "remplacer_texte",
                "bloc_id": "B2",
                "ancien": "gamma",
                "nouveau": "delta",
            }
        ],
    )
    assert resultat["version"] == 2
    assert lire_document_lettre(dossier / "O001_lettre.json").blocs[1].texte == "delta"
    versions = dossier / "versions"
    archive_v1 = versions / "O001_lettre_v1.json"
    archive_v1_bis = versions / "O001_lettre_v1_2.json"
    assert archive_v1.exists() and archive_v1_bis.exists()
    doc_v1 = lire_document_lettre(archive_v1)
    doc_v1_bis = lire_document_lettre(archive_v1_bis)
    assert doc_v1.version == 1 and doc_v1.blocs[1].texte == "alpha"
    assert doc_v1_bis.version == 1 and doc_v1_bis.blocs[1].texte == "gamma"


def _preparer_lettre_avec_archive(tmp_path: Path) -> ContexteAgent:
    ctx = _contexte(tmp_path)
    _ecrire_lettre(
        ctx,
        [("introduction", "Madame, Monsieur [O001§1]."), ("corps", "alpha")],
        version=2,
    )
    versions = ctx.sortie_dir / "lettres" / "versions"
    versions.mkdir(parents=True, exist_ok=True)
    (versions / "O001_lettre_v2.json").write_text(
        '{"archive": "existante"}', encoding="utf-8"
    )
    return ctx


def _rendu_en_panne(*args: Any, **kwargs: Any) -> Any:
    raise RuntimeError("rendu docx en panne")


def test_modifier_lettre_echec_rendu_fichiers_inchanges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = _preparer_lettre_avec_archive(tmp_path)
    dossier = ctx.sortie_dir / "lettres"
    avant = _instantanee(dossier)
    monkeypatch.setattr("src.agent.tools.rendre_lettre_docx", _rendu_en_panne)
    resultat = modifier_lettre(
        ctx,
        "O001",
        [
            {
                "op": "remplacer_texte",
                "bloc_id": "B2",
                "ancien": "alpha",
                "nouveau": "beta",
            }
        ],
    )
    assert resultat.get("rollback") is True
    assert "rendu docx en panne" in resultat["erreur"]
    assert _instantanee(dossier) == avant


def test_modifier_lettre_echec_remplacement_restaure_tout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = _preparer_lettre_avec_archive(tmp_path)
    dossier = ctx.sortie_dir / "lettres"
    avant = _instantanee(dossier)
    vrai_replace = os.replace
    appels = {"n": 0}

    def faux_replace(src: Any, dst: Any) -> None:
        appels["n"] += 1
        if appels["n"] == 2:
            raise OSError("remplacement en panne")
        vrai_replace(src, dst)

    monkeypatch.setattr("src.agent.tools.os.replace", faux_replace)
    resultat = modifier_lettre(
        ctx,
        "O001",
        [
            {
                "op": "remplacer_texte",
                "bloc_id": "B2",
                "ancien": "alpha",
                "nouveau": "beta",
            }
        ],
    )
    assert resultat.get("rollback") is True
    assert "remplacement en panne" in resultat["erreur"]
    assert _instantanee(dossier) == avant


def _preparer_cv_avec_archive(tmp_path: Path) -> ContexteAgent:
    ctx = _contexte(tmp_path, template_cv="moderne", cv_markdown=CV_TEST)
    adapter_cv(ctx, "O001")
    versions = ctx.sortie_dir / "cv" / "versions"
    versions.mkdir(parents=True, exist_ok=True)
    (versions / "O001_cv_v1.json").write_text(
        '{"archive": "cv"}', encoding="utf-8"
    )
    return ctx


def test_modifier_cv_echec_rendu_fichiers_inchanges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = _preparer_cv_avec_archive(tmp_path)
    dossier = ctx.sortie_dir / "cv"
    avant = _instantanee(dossier)
    monkeypatch.setattr("src.agent.tools.rendre_cv_docx", _rendu_en_panne)
    resultat = modifier_cv(ctx, "O001", [{"op": "modifier_titre", "titre": "Nouveau"}])
    assert resultat.get("rollback") is True
    assert "rendu docx en panne" in resultat["erreur"]
    assert _instantanee(dossier) == avant


def test_modifier_cv_echec_remplacement_restaure_tout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = _preparer_cv_avec_archive(tmp_path)
    dossier = ctx.sortie_dir / "cv"
    avant = _instantanee(dossier)
    vrai_replace = os.replace
    appels = {"n": 0}

    def faux_replace(src: Any, dst: Any) -> None:
        appels["n"] += 1
        if appels["n"] == 2:
            raise OSError("remplacement cv en panne")
        vrai_replace(src, dst)

    monkeypatch.setattr("src.agent.tools.os.replace", faux_replace)
    resultat = modifier_cv(ctx, "O001", [{"op": "modifier_titre", "titre": "Nouveau"}])
    assert resultat.get("rollback") is True
    assert "remplacement cv en panne" in resultat["erreur"]
    assert _instantanee(dossier) == avant


def test_verifier_lettre_json_fences_non_dict_problemes_dict_et_vide(
    tmp_path: Path,
) -> None:
    blocs = [
        ("introduction", "Madame, Monsieur [O001§1]."),
        ("corps", "Je maîtrise Python [CV§1]."),
    ]

    ctx_fences = _contexte(
        tmp_path / "fences",
        client=FauxClient(['```json\n{"verdict": "ok", "problemes": []}\n```']),
    )
    _ecrire_lettre(ctx_fences, blocs)
    verif_fences = verifier_lettre(ctx_fences, "O001")
    assert verif_fences["verdict"] == "ok"
    assert verif_fences["problemes"] == []
    assert verif_fences["problemes_localises"] == []

    ctx_non_dict = _contexte(
        tmp_path / "non_dict", client=FauxClient(["[1, 2, 3]"])
    )
    _ecrire_lettre(ctx_non_dict, blocs)
    verif_non_dict = verifier_lettre(ctx_non_dict, "O001")
    assert verif_non_dict["verdict"] == "corriger"
    assert "critique LLM illisible : objet JSON attendu" in verif_non_dict["problemes"]
    assert any(
        probleme["message"] == "critique LLM illisible : objet JSON attendu"
        for probleme in verif_non_dict["problemes_localises"]
    )

    ctx_dict = _contexte(
        tmp_path / "dict",
        client=FauxClient(
            [
                json.dumps(
                    {
                        "verdict": "corriger",
                        "problemes": {"bloc_id": "B2", "message": "probleme dict"},
                    }
                )
            ]
        ),
    )
    _ecrire_lettre(ctx_dict, blocs)
    verif_dict = verifier_lettre(ctx_dict, "O001")
    assert verif_dict["verdict"] == "corriger"
    assert any(
        probleme["bloc_id"] == "B2" and probleme["message"] == "probleme dict"
        for probleme in verif_dict["problemes_localises"]
    )

    ctx_vide = _contexte(
        tmp_path / "vide",
        client=FauxClient([json.dumps({"verdict": "corriger", "problemes": []})]),
    )
    _ecrire_lettre(ctx_vide, blocs)
    verif_vide = verifier_lettre(ctx_vide, "O001")
    assert verif_vide["verdict"] == "corriger"
    assert "verdict corriger sans problème détaillé" in verif_vide["problemes"]
    assert any(
        probleme["message"] == "verdict corriger sans problème détaillé"
        for probleme in verif_vide["problemes_localises"]
    )


def test_restaurer_snapshot_signale_echec_rendu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.levels import correction

    ctx = _contexte(tmp_path)
    doc = _ecrire_lettre(ctx, [("introduction", "Madame.")])
    assert correction._restaurer_snapshot(ctx, "O001", {"doc": None}) is True
    monkeypatch.setattr(correction, "rendre_lettre_docx", _rendu_en_panne)
    assert correction._restaurer_snapshot(ctx, "O001", {"doc": doc}) is False
