from __future__ import annotations

import hashlib
import os
import shutil
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import gradio as gr

from src.config import ROOT
from src.ui import etat as etat_mod
from src.ui.chat import executer_tour
from src.ui.cv_upload import EXTENSIONS_ACCEPTEES, extraire_cv

try:  # ZeroGPU sur Hugging Face Spaces exige une fonction @spaces.GPU au démarrage
    import spaces
except ImportError:
    spaces = None

if spaces is not None:

    @spaces.GPU
    def _marqueur_zerogpu() -> None:
        """Marqueur ZeroGPU inutilisé (aucun quota GPU consommé)."""


STORAGE_KEY = "jobpilot_conversations_v1"
SECRET_ETAT_DEFAUT = "jobpilot-ui-state-v1"
MAX_CACHE_CV = 8
SUIVI_DEMO = ROOT / "data" / "suivi" / "suivi_demo.xlsx"
SUIVI_SANDBOX = ROOT / "out" / "ui" / "suivi.xlsx"
CV_PROJET = ROOT / "data" / "cv" / "cv.md"

_VERROU = threading.Lock()
_RESSOURCES: Ressources | None = None


@dataclass
class Ressources:
    client: Any
    passages: list[Any]
    offres: dict[str, Any]
    profil: Any
    dense: Any
    retriever_base: Any
    _cache_cv: dict[str, Any] = field(default_factory=dict)
    _verrou_cv: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def retriever_pour_cv(self, markdown: str) -> Any:
        from src.cv import normaliser_cv_markdown
        from src.rag.retriever import HybridRetriever

        normalise = normaliser_cv_markdown(markdown)
        cle = hashlib.sha256(normalise.encode("utf-8")).hexdigest()
        with self._verrou_cv:
            if cle in self._cache_cv:
                return self._cache_cv[cle]
            retriever = HybridRetriever.avec_cv(
                self.passages, self.dense, self.client, normalise
            )
            while len(self._cache_cv) >= MAX_CACHE_CV:
                self._cache_cv.pop(next(iter(self._cache_cv)), None)
            self._cache_cv[cle] = retriever
            return retriever


def charger_ressources() -> Ressources:
    """Charge (une seule fois) client, corpus, index et retriever de base."""
    global _RESSOURCES
    if _RESSOURCES is not None:
        return _RESSOURCES
    with _VERROU:
        if _RESSOURCES is not None:
            return _RESSOURCES
        from src.config import settings
        from src.llm.client import LLMClient
        from src.matching import charger_profil_cv
        from src.rag.bm25 import BM25
        from src.rag.corpus import charger_corpus, charger_snapshot
        from src.rag.dense import DenseIndex
        from src.rag.retriever import HybridRetriever

        client = LLMClient()
        passages, docs = charger_corpus(ROOT / "data" / "corpus")
        offres_liste = charger_snapshot(
            ROOT / "data" / "snapshot" / "offers_2026-12-03.json"
        )
        code_par_source = {
            document["source_id"]: document["doc_id"]
            for document in docs
            if document["type"] == "offre"
        }
        offres = {
            code_par_source[offre.source_id]: offre
            for offre in offres_liste
            if offre.source_id in code_par_source
        }
        profil = charger_profil_cv(CV_PROJET)
        dense = DenseIndex.load(settings.chemin_index)
        retriever = HybridRetriever(passages, BM25(passages), dense, client)
        _RESSOURCES = Ressources(
            client=client,
            passages=passages,
            offres=offres,
            profil=profil,
            dense=dense,
            retriever_base=retriever,
        )
        return _RESSOURCES


def assurer_suivi_sandbox(*, ecraser: bool = False) -> Path:
    """Copie le suivi démo vers le sandbox out/ui (jamais l'inverse)."""
    if ecraser or not SUIVI_SANDBOX.exists():
        SUIVI_SANDBOX.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SUIVI_DEMO, SUIVI_SANDBOX)
    return SUIVI_SANDBOX


def auth_selon_env() -> tuple[str, str] | None:
    user = os.getenv("JOBPILOT_UI_USER", "").strip()
    password = os.getenv("JOBPILOT_UI_PASSWORD", "").strip()
    if user and password:
        return (user, password)
    return None


def secret_etat() -> str:
    """Clé d'obfuscation stable de BrowserState (pas un secret de sécurité)."""
    return os.getenv("JOBPILOT_STATE_SECRET", "").strip() or SECRET_ETAT_DEFAUT


def nom_serveur() -> str:
    """Écoute sur 0.0.0.0 derrière un PaaS (Render, HF Spaces), sinon en local."""
    valeur = os.getenv("GRADIO_SERVER_NAME", "").strip()
    if valeur:
        return valeur
    if os.getenv("SPACE_ID", "").strip() or os.getenv("PORT", "").strip():
        return "0.0.0.0"
    return "127.0.0.1"


PORT_DEFAUT = 7860


def port_serveur() -> int:
    """Port d'écoute : GRADIO_SERVER_PORT prioritaire, sinon PORT (Render), sinon 7860."""
    for nom in ("GRADIO_SERVER_PORT", "PORT"):
        valeur = os.getenv(nom, "").strip()
        if valeur:
            try:
                return int(valeur)
            except ValueError:
                return PORT_DEFAUT
    return PORT_DEFAUT


def normaliser_niveau(valeur: Any) -> int:
    try:
        niveau = int(valeur)
    except (TypeError, ValueError):
        return 2
    return niveau if niveau in (0, 1, 2, 3) else 2


def _statut_cv(conv: dict[str, Any]) -> str:
    cv = conv.get("cv")
    if cv:
        return f"CV personnalisé : **{cv['nom']}**"
    return "CV du projet : `data/cv/cv.md`"


def _messages_affichage(conv: dict[str, Any]) -> list[dict[str, str]]:
    return [{"role": m["role"], "content": m["content"]} for m in conv["messages"]]


def _maj_radio(etat: dict[str, Any]) -> Any:
    conv = etat_mod.conversation_active(etat)
    return gr.update(choices=etat_mod.choix_conversations(etat), value=conv["id"])


def _erreur_lisible(exc: BaseException) -> str:
    from src.config import settings

    if not settings.has_llm:
        return (
            "clé API absente (OPENCODE_API_KEY). Renseignez .env puis relancez l'application."
        )
    texte = str(exc).replace("\n", " ").strip()
    return f"{type(exc).__name__} : {texte[:500]}" if texte else type(exc).__name__


def on_load(etat: Any) -> tuple[Any, ...]:
    etat = etat_mod.normaliser_etat(etat)
    conv = etat_mod.conversation_active(etat)
    return (
        etat,
        _maj_radio(etat),
        _messages_affichage(conv),
        _statut_cv(conv),
        gr.update(visible=conv.get("cv") is not None),
        "",
    )


def on_nouvelle_conversation(etat: Any) -> tuple[Any, ...]:
    etat = etat_mod.nouvelle_conversation(etat_mod.normaliser_etat(etat))
    conv = etat_mod.conversation_active(etat)
    return (
        etat,
        _maj_radio(etat),
        _messages_affichage(conv),
        _statut_cv(conv),
        gr.update(visible=False),
        "",
    )


def on_selectionner(etat: Any, conv_id: Any) -> tuple[Any, ...]:
    etat = etat_mod.selectionner_conversation(etat_mod.normaliser_etat(etat), conv_id)
    conv = etat_mod.conversation_active(etat)
    return (
        etat,
        _messages_affichage(conv),
        _statut_cv(conv),
        gr.update(visible=conv.get("cv") is not None),
        "",
    )


def on_supprimer(etat: Any) -> tuple[Any, ...]:
    etat = etat_mod.supprimer_conversation(etat_mod.normaliser_etat(etat))
    conv = etat_mod.conversation_active(etat)
    return (
        etat,
        _maj_radio(etat),
        _messages_affichage(conv),
        _statut_cv(conv),
        gr.update(visible=conv.get("cv") is not None),
        "",
    )


def on_cv_upload(etat: Any, chemin: Any) -> tuple[Any, ...]:
    etat = etat_mod.normaliser_etat(etat)
    conv = etat_mod.conversation_active(etat)
    if not chemin:
        return etat, _statut_cv(conv), gr.update(visible=conv.get("cv") is not None), None
    try:
        markdown = extraire_cv(chemin)
    except Exception as exc:  # noqa: BLE001 - erreur affichée dans la sidebar
        message = f"⚠️ {exc}\n\n{_statut_cv(conv)}"
        return etat, message, gr.update(visible=conv.get("cv") is not None), None
    etat = etat_mod.attacher_cv(etat, Path(chemin).name, markdown)
    conv = etat_mod.conversation_active(etat)
    return etat, _statut_cv(conv), gr.update(visible=True), None


def on_cv_projet(etat: Any) -> tuple[Any, ...]:
    etat = etat_mod.retirer_cv(etat_mod.normaliser_etat(etat))
    conv = etat_mod.conversation_active(etat)
    return etat, _statut_cv(conv), gr.update(visible=False)


def on_reset_suivi() -> str:
    try:
        assurer_suivi_sandbox(ecraser=True)
    except Exception as exc:  # noqa: BLE001
        return f"⚠️ Impossible de réinitialiser le suivi : {type(exc).__name__}"
    return "✅ Suivi réinitialisé depuis la démo."


def on_envoyer(
    etat: Any,
    question: str,
    niveau: int,
    autoriser_excel: bool,
) -> Any:
    autoriser = bool(autoriser_excel)
    niveau_valide = normaliser_niveau(niveau)
    etat_propre = etat_mod.normaliser_etat(etat)
    try:
        ressources = charger_ressources()
        erreur_chargement = ""
    except Exception as exc:  # noqa: BLE001 - affichée dans le chat
        ressources = None
        erreur_chargement = _erreur_lisible(exc)
    for mise_a_jour in executer_tour(
        etat=etat_propre,
        question=question,
        niveau=niveau_valide,
        autoriser_excel=autoriser,
        ressources=ressources,
        erreur_chargement=erreur_chargement,
    ):
        et = mise_a_jour["etat"]
        conv = etat_mod.conversation_active(et)
        yield (
            et,
            _maj_radio(et),
            mise_a_jour["messages"],
            mise_a_jour["activite"],
            "",
            False,
            _statut_cv(conv),
            gr.update(visible=conv.get("cv") is not None),
        )


def build_app() -> gr.Blocks:
    assurer_suivi_sandbox()
    with gr.Blocks(title="JobPilot") as demo:
        etat = gr.BrowserState(
            default_value=None, storage_key=STORAGE_KEY, secret=secret_etat()
        )
        with gr.Sidebar(label="JobPilot", open=True, width=320):
            gr.Markdown("# JobPilot\nAssistant de candidature mesuré")
            bouton_nouvelle = gr.Button("＋ Nouvelle conversation", variant="primary")
            radio_conversations = gr.Radio(
                choices=[], value=None, label="Conversations", container=True
            )
            bouton_supprimer = gr.Button("Supprimer", variant="stop")
            gr.Markdown("---\n### CV")
            fichier_cv = gr.File(
                label="CV personnalisé (glisser-déposer : PDF, DOCX, TXT, MD)",
                file_types=list(EXTENSIONS_ACCEPTEES),
                file_count="single",
                type="filepath",
            )
            statut_cv = gr.Markdown(_statut_cv({"cv": None}))
            bouton_cv_projet = gr.Button("Revenir au CV du projet", visible=False)
            gr.Markdown("---\n### Suivi Excel")
            bouton_reset_suivi = gr.Button("Réinitialiser le suivi")
            statut_suivi = gr.Markdown("")

        chatbot = gr.Chatbot(label="Conversation", height=560)
        activite = gr.Markdown("_Aucune activité pour ce tour._", label="Activité de l'agent")
        with gr.Row():
            question = gr.Textbox(
                placeholder="Posez une question, par exemple : trouve-moi des offres de data à Paris",
                show_label=False,
                scale=5,
                lines=2,
            )
            bouton_envoyer = gr.Button("Envoyer", variant="primary", scale=1)
        with gr.Row():
            niveau = gr.Radio(
                choices=[
                    ("N0 — LLM seul", 0),
                    ("N1 — RAG", 1),
                    ("N2 — Agent outils", 2),
                    ("N3 — Agent + critique", 3),
                ],
                value=2,
                label="Niveau de raisonnement",
            )
            autoriser_excel = gr.Checkbox(
                label="Autoriser l'écriture Excel (suivi) pour ce message",
                value=False,
            )

        demo.load(
            fn=on_load,
            inputs=[etat],
            outputs=[etat, radio_conversations, chatbot, statut_cv, bouton_cv_projet, activite],
        )
        bouton_nouvelle.click(
            fn=on_nouvelle_conversation,
            inputs=[etat],
            outputs=[
                etat,
                radio_conversations,
                chatbot,
                statut_cv,
                bouton_cv_projet,
                activite,
            ],
        )
        radio_conversations.change(
            fn=on_selectionner,
            inputs=[etat, radio_conversations],
            outputs=[etat, chatbot, statut_cv, bouton_cv_projet, activite],
        )
        bouton_supprimer.click(
            fn=on_supprimer,
            inputs=[etat],
            outputs=[
                etat,
                radio_conversations,
                chatbot,
                statut_cv,
                bouton_cv_projet,
                activite,
            ],
        )
        fichier_cv.upload(
            fn=on_cv_upload,
            inputs=[etat, fichier_cv],
            outputs=[etat, statut_cv, bouton_cv_projet, fichier_cv],
        )
        bouton_cv_projet.click(
            fn=on_cv_projet,
            inputs=[etat],
            outputs=[etat, statut_cv, bouton_cv_projet],
        )
        bouton_reset_suivi.click(
            fn=on_reset_suivi,
            inputs=None,
            outputs=[statut_suivi],
        )
        entrees = [etat, question, niveau, autoriser_excel]
        sorties = [
            etat,
            radio_conversations,
            chatbot,
            activite,
            question,
            autoriser_excel,
            statut_cv,
            bouton_cv_projet,
        ]
        bouton_envoyer.click(fn=on_envoyer, inputs=entrees, outputs=sorties)
        question.submit(fn=on_envoyer, inputs=entrees, outputs=sorties)
    return demo


def main() -> None:
    demo = build_app()
    demo.launch(
        server_name=nom_serveur(),
        server_port=port_serveur(),
        auth=auth_selon_env(),
        theme=gr.themes.Soft(),
    )


if __name__ == "__main__":
    main()
