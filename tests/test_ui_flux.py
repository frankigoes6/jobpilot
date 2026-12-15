from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import app
from src.levels import streaming
from src.schemas import Citation, CVProfil, Offre, ReponseRAG
from src.ui import etat as E
from src.ui.chat import executer_tour, formater_footer


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def _etat_avec_question() -> dict[str, Any]:
    etat = E.normaliser_etat(None)
    etat = E.ajouter_message(etat, "user", "Question précédente")
    etat = E.ajouter_message(etat, "assistant", "Réponse précédente")
    return E.maj_memoire(
        etat,
        [
            {"role": "user", "content": "Question précédente"},
            {"role": "assistant", "content": "Réponse précédente"},
        ],
        "",
    )


def test_flux_complet_streaming_footer_et_memoire(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vus: dict[str, Any] = {}

    def faux_flux(niveau, client, question, *, ctx=None, retriever=None, historique=None, resume="", **kwargs):
        vus.update(
            niveau=niveau,
            question=question,
            ctx=ctx,
            retriever=retriever,
            historique=list(historique or []),
            resume=resume,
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
        fichier = dossier / "O001_lettre.md"
        fichier.write_text("# Lettre", encoding="utf-8")
        yield {"type": "fin", "reponse": _reponse()}

    monkeypatch.setattr(streaming, "repondre_en_flux", faux_flux)

    ressources = FakeRessources()
    mises_a_jour = list(
        executer_tour(
            etat=_etat_avec_question(),
            question="Question courante",
            niveau=2,
            autoriser_excel=False,
            ressources=ressources,
            racine_sortie=tmp_path,
        )
    )

    assert len(mises_a_jour) >= 7
    contenus_assistant = [
        m["messages"][-1]["content"] for m in mises_a_jour if m["messages"][-1]["role"] == "assistant"
    ]
    # Streaming vrai token par token : "Bon" visible avant "Bonjour".
    assert "Bon" in contenus_assistant
    assert "Bonjour" in contenus_assistant
    assert contenus_assistant.index("Bon") < contenus_assistant.index("Bonjour")

    activites = [m["activite"] for m in mises_a_jour]
    assert any("Réflexion…" in a for a in activites)
    assert any("🔧 rechercher_offres" in a and "en cours" in a for a in activites)
    assert any("✅ rechercher_offres" in a for a in activites)

    final = mises_a_jour[-1]
    assert final["termine"] is True
    contenu_final = final["messages"][-1]["content"]
    assert contenu_final.startswith("Bonjour")
    assert "---" in contenu_final
    assert "**Sources** : [O001§1] extrait source" in contenu_final
    assert "**Outils** : rechercher_offres" in contenu_final
    assert "**Artefacts** : lettre" in contenu_final
    assert "O001_lettre.md" in contenu_final
    assert "**Coût** : 12 tokens in / 34 tokens out" in contenu_final
    assert "0.0012 USD" in contenu_final
    assert "modèle modele-test" in contenu_final
    assert "niveau N2" in contenu_final

    # Le flux a reçu la bonne question, le bon niveau, l'historique sans la question courante.
    assert vus["niveau"] == 2
    assert vus["question"] == "Question courante"
    assert vus["historique"] == [
        {"role": "user", "content": "Question précédente"},
        {"role": "assistant", "content": "Réponse précédente"},
    ]
    assert vus["resume"] == ""
    ctx = vus["ctx"]
    assert ctx.suivi_path == tmp_path / "suivi.xlsx"
    assert ctx.sortie_dir == tmp_path / "conversations" / final["conv_id"]
    assert ctx.cv_markdown is None
    assert ctx.retriever is ressources.retriever_base
    assert ctx.confirmer("test") is False

    # État persisté : message affiché avec footer, mémoire sans footer.
    conv = E.conversation_active(final["etat"])
    assert conv["titre"] == "Question précédente"
    assert conv["messages"][-1]["content"] == contenu_final
    assert conv["memoire"][-1] == {"role": "assistant", "content": "Bonjour"}
    assert conv["memoire"][-2] == {"role": "user", "content": "Question courante"}
    assert conv["memoire"][0] == {"role": "user", "content": "Question précédente"}


def test_erreur_api_capturee(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def faux_flux(*args, **kwargs):
        yield {"type": "token", "texte": "Début"}
        raise RuntimeError("panne réseau simulée")

    monkeypatch.setattr(streaming, "repondre_en_flux", faux_flux)

    mises_a_jour = list(
        executer_tour(
            etat=E.normaliser_etat(None),
            question="Question",
            niveau=2,
            autoriser_excel=False,
            ressources=FakeRessources(),
            racine_sortie=tmp_path,
        )
    )
    final = mises_a_jour[-1]
    assert final["termine"] is True
    contenu = final["messages"][-1]["content"]
    assert "Début" in contenu
    assert "⚠️ Erreur : RuntimeError : panne réseau simulée" in contenu
    conv = E.conversation_active(final["etat"])
    assert conv["messages"][-1]["content"] == contenu
    assert conv["memoire"][-1]["role"] == "assistant"
    assert "panne réseau simulée" in conv["memoire"][-1]["content"]
    assert conv["messages"][0]["role"] == "user"


def test_erreur_sans_cle_api(tmp_path: Path) -> None:
    mises_a_jour = list(
        executer_tour(
            etat=E.normaliser_etat(None),
            question="Bonjour",
            niveau=2,
            autoriser_excel=False,
            ressources=None,
            erreur_chargement="clé API absente (OPENCODE_API_KEY)",
            racine_sortie=tmp_path,
        )
    )
    final = mises_a_jour[-1]
    assert final["termine"] is True
    assert "⚠️ Erreur : clé API absente" in final["messages"][-1]["content"]
    conv = E.conversation_active(final["etat"])
    assert len(conv["messages"]) == 2
    assert len(conv["memoire"]) == 2


def test_excel_refus_sans_ecriture_et_demo_intacte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    demo = Path("data/suivi/suivi_demo.xlsx")
    hash_avant = _hash(demo)
    appels_confirmer: list[bool] = []

    def faux_flux(niveau, client, question, *, ctx=None, **kwargs):
        accord = ctx.confirmer("mettre_a_jour_suivi")
        appels_confirmer.append(accord)
        if not accord:
            yield {
                "type": "outil",
                "nom": "mettre_a_jour_suivi",
                "arguments": {},
                "statut": "refus",
                "resume": "refusé par l'utilisateur",
            }
        yield {"type": "fin", "reponse": _reponse()}

    monkeypatch.setattr(streaming, "repondre_en_flux", faux_flux)

    final = list(
        executer_tour(
            etat=E.normaliser_etat(None),
            question="Postule à O001",
            niveau=2,
            autoriser_excel=False,
            ressources=FakeRessources(),
            racine_sortie=tmp_path,
        )
    )[-1]
    assert appels_confirmer == [False]
    assert not (tmp_path / "suivi.xlsx").exists()
    assert any("🚫 mettre_a_jour_suivi" in m["activite"] for m in [final])
    assert _hash(demo) == hash_avant


def test_excel_autorise_ecrit_dans_sandbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    demo = Path("data/suivi/suivi_demo.xlsx")
    hash_avant = _hash(demo)
    appels_confirmer: list[bool] = []

    def faux_flux(niveau, client, question, *, ctx=None, **kwargs):
        accord = ctx.confirmer("mettre_a_jour_suivi")
        appels_confirmer.append(accord)
        if accord:
            from src.agent.tools import mettre_a_jour_suivi

            resultat = mettre_a_jour_suivi(ctx, "O001", "Postulé")
            yield {
                "type": "outil",
                "nom": "mettre_a_jour_suivi",
                "arguments": {"offre_id": "O001"},
                "statut": "ok" if resultat.get("ok") else "erreur",
                "resume": "mise à jour",
            }
        yield {"type": "fin", "reponse": _reponse()}

    monkeypatch.setattr(streaming, "repondre_en_flux", faux_flux)

    final = list(
        executer_tour(
            etat=E.normaliser_etat(None),
            question="Postule à O001",
            niveau=2,
            autoriser_excel=True,
            ressources=FakeRessources(),
            racine_sortie=tmp_path,
        )
    )[-1]
    assert appels_confirmer == [True]
    assert (tmp_path / "suivi.xlsx").exists()
    assert _hash(demo) == hash_avant
    assert final["termine"] is True


def test_cv_custom_transmis_a_la_conversation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vus: dict[str, Any] = {}

    def faux_flux(niveau, client, question, *, ctx=None, retriever=None, **kwargs):
        vus["ctx"] = ctx
        vus["retriever"] = retriever
        yield {"type": "fin", "reponse": _reponse()}

    monkeypatch.setattr(streaming, "repondre_en_flux", faux_flux)

    ressources = FakeRessources()
    etat = E.normaliser_etat(None)
    markdown = "# CV\n\n## CV\n\nData analyst Python SQL"
    etat = E.attacher_cv(etat, "cv_custom.txt", markdown)
    list(
        executer_tour(
            etat=etat,
            question="Question",
            niveau=2,
            autoriser_excel=False,
            ressources=ressources,
            racine_sortie=tmp_path,
        )
    )
    assert ressources.cv_demandes and "Data analyst Python SQL" in ressources.cv_demandes[0]
    ctx = vus["ctx"]
    assert ctx.cv_markdown is not None and "Data analyst Python SQL" in ctx.cv_markdown
    assert ctx.cv_source == "CV importé : cv_custom.txt"
    assert vus["retriever"].nom == "cv"


def test_footer_sans_source_ni_artefact() -> None:
    reponse = ReponseRAG(demande="q", niveau=0, reponse="ok", modele="m")
    footer = formater_footer(reponse, None)
    assert "**Sources** : aucune" in footer
    assert "**Outils** : aucun" in footer
    assert "**Artefacts** : aucun" in footer
    assert "niveau N0" in footer


def test_build_app_retourne_blocks_sans_charger_les_ressources() -> None:
    app._RESSOURCES = None
    demo = app.build_app()
    import gradio as gr

    assert isinstance(demo, gr.Blocks)
    assert app._RESSOURCES is None


def test_marqueur_zerogpu_conditionnel() -> None:
    if app.spaces is None:
        assert not hasattr(app, "_marqueur_zerogpu")
    else:
        assert callable(app._marqueur_zerogpu)
        assert app._marqueur_zerogpu() is None


def test_auth_selon_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JOBPILOT_UI_USER", raising=False)
    monkeypatch.delenv("JOBPILOT_UI_PASSWORD", raising=False)
    assert app.auth_selon_env() is None
    monkeypatch.setenv("JOBPILOT_UI_USER", " alice ")
    monkeypatch.setenv("JOBPILOT_UI_PASSWORD", " secret ")
    assert app.auth_selon_env() == ("alice", "secret")
    monkeypatch.setenv("JOBPILOT_UI_PASSWORD", "   ")
    assert app.auth_selon_env() is None
    monkeypatch.setenv("JOBPILOT_UI_USER", "   ")
    monkeypatch.setenv("JOBPILOT_UI_PASSWORD", "secret")
    assert app.auth_selon_env() is None


def test_footer_ignore_les_anciens_artefacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def flux_avec_fichier(niveau, client, question, *, ctx=None, **kwargs):
        dossier = ctx.sortie_dir / "lettres"
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "O001_lettre.md").write_text("# Lettre", encoding="utf-8")
        yield {"type": "fin", "reponse": _reponse()}

    def flux_sans_fichier(niveau, client, question, *, ctx=None, **kwargs):
        yield {"type": "fin", "reponse": _reponse()}

    etat = E.normaliser_etat(None)
    monkeypatch.setattr(streaming, "repondre_en_flux", flux_avec_fichier)
    premier = list(
        executer_tour(
            etat=etat,
            question="Premier tour",
            niveau=2,
            autoriser_excel=False,
            ressources=FakeRessources(),
            racine_sortie=tmp_path,
        )
    )[-1]
    assert "O001_lettre.md" in premier["messages"][-1]["content"]

    monkeypatch.setattr(streaming, "repondre_en_flux", flux_sans_fichier)
    second = list(
        executer_tour(
            etat=premier["etat"],
            question="Deuxième tour",
            niveau=2,
            autoriser_excel=False,
            ressources=FakeRessources(),
            racine_sortie=tmp_path,
        )
    )[-1]
    contenu = second["messages"][-1]["content"]
    assert "**Artefacts** : lettre" in contenu
    assert "O001_lettre.md" not in contenu
    assert "fichiers :" not in contenu


def test_cache_cv_borne(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.rag.retriever import HybridRetriever

    compteur = {"n": 0}

    def faux_avec_cv(cls, passages_base, dense, client, cv_markdown, k_rrf=60, pool=50):
        compteur["n"] += 1
        return SimpleNamespace(markdown=cv_markdown, numero=compteur["n"])

    monkeypatch.setattr(HybridRetriever, "avec_cv", classmethod(faux_avec_cv))
    ressources = app.Ressources(
        client=object(),
        passages=[],
        offres={},
        profil=None,
        dense=object(),
        retriever_base=None,
    )
    marques = {}
    for i in range(10):
        markdown = f"# CV\n\n## CV\n\nContenu numéro {i} avec assez de texte"
        retriever = ressources.retriever_pour_cv(markdown)
        if i == 0:
            marques["md"] = markdown
            marques["obj"] = retriever
    assert app.MAX_CACHE_CV == 8
    assert len(ressources._cache_cv) == 8
    assert compteur["n"] == 10

    # Le plus ancien a été évincé puis reconstruit.
    reconstruit = ressources.retriever_pour_cv(marques["md"])
    assert compteur["n"] == 11
    assert reconstruit is not marques["obj"]

    # Un récent reste servi par le cache.
    recent = "# CV\n\n## CV\n\nContenu numéro 9 avec assez de texte"
    avant = compteur["n"]
    ressources.retriever_pour_cv(recent)
    assert compteur["n"] == avant
    assert len(ressources._cache_cv) == 8


def test_normaliser_niveau_et_handler_on_envoyer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert app.normaliser_niveau(None) == 2
    assert app.normaliser_niveau("abc") == 2
    assert app.normaliser_niveau(9) == 2
    assert app.normaliser_niveau("0") == 0
    assert app.normaliser_niveau(3) == 3

    def echec() -> None:
        raise RuntimeError("clé absente")

    monkeypatch.setattr(app, "charger_ressources", echec)
    resultats = list(app.on_envoyer(E.normaliser_etat(None), "Bonjour", None, True))
    assert resultats
    dernier = resultats[-1]
    assert dernier[4] == ""  # question vidée
    assert dernier[5] is False  # case Excel réinitialisée
    assert "⚠️ Erreur" in dernier[2][-1]["content"]


def test_nom_serveur_et_secret_etat(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GRADIO_SERVER_NAME", raising=False)
    monkeypatch.delenv("SPACE_ID", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    assert app.nom_serveur() == "127.0.0.1"
    monkeypatch.setenv("SPACE_ID", "demo-space")
    assert app.nom_serveur() == "0.0.0.0"
    monkeypatch.setenv("GRADIO_SERVER_NAME", "localhost")
    assert app.nom_serveur() == "localhost"
    monkeypatch.delenv("GRADIO_SERVER_NAME", raising=False)
    monkeypatch.setenv("GRADIO_SERVER_NAME", "   ")
    assert app.nom_serveur() == "0.0.0.0"
    monkeypatch.delenv("SPACE_ID", raising=False)
    monkeypatch.delenv("JOBPILOT_STATE_SECRET", raising=False)
    assert app.secret_etat() == app.SECRET_ETAT_DEFAUT
    monkeypatch.setenv("JOBPILOT_STATE_SECRET", "  mon-obfuscation  ")
    assert app.secret_etat() == "mon-obfuscation"


def test_nom_serveur_port_seul_et_priorite_serveur_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GRADIO_SERVER_NAME", raising=False)
    monkeypatch.delenv("SPACE_ID", raising=False)
    monkeypatch.setenv("PORT", "10000")
    assert app.nom_serveur() == "0.0.0.0"
    monkeypatch.setenv("GRADIO_SERVER_NAME", "  exemple.com  ")
    assert app.nom_serveur() == "exemple.com"


def test_port_serveur_priorites_et_defaut(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GRADIO_SERVER_PORT", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    assert app.port_serveur() == 7860
    monkeypatch.setenv("PORT", "10000")
    assert app.port_serveur() == 10000
    monkeypatch.setenv("GRADIO_SERVER_PORT", " 7861 ")
    assert app.port_serveur() == 7861
    monkeypatch.setenv("GRADIO_SERVER_PORT", "   ")
    assert app.port_serveur() == 10000
    monkeypatch.setenv("GRADIO_SERVER_PORT", "invalide")
    assert app.port_serveur() == 7860


def test_browserstate_secret_stable(monkeypatch: pytest.MonkeyPatch) -> None:
    from gradio import BrowserState

    monkeypatch.delenv("JOBPILOT_STATE_SECRET", raising=False)
    demo1 = app.build_app()
    demo2 = app.build_app()
    etats1 = [b for b in demo1.blocks.values() if isinstance(b, BrowserState)]
    etats2 = [b for b in demo2.blocks.values() if isinstance(b, BrowserState)]
    assert len(etats1) == 1 and len(etats2) == 1
    assert etats1[0].storage_key == app.STORAGE_KEY
    assert etats1[0].secret == app.SECRET_ETAT_DEFAUT
    assert etats1[0].secret == etats2[0].secret
