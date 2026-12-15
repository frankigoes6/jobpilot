from __future__ import annotations

from pathlib import Path

from docx import Document
from pypdf import PdfReader

from src.cv import normaliser_cv_markdown

EXTENSIONS_ACCEPTEES = (".pdf", ".docx", ".txt", ".md", ".markdown")
MIN_CARACTERES = 20


def _lire_pdf(chemin: Path) -> str:
    lecteur = PdfReader(str(chemin))
    return "\n".join((page.extract_text() or "") for page in lecteur.pages)


def _lire_docx(chemin: Path) -> str:
    document = Document(str(chemin))
    return "\n".join(p.text for p in document.paragraphs if p.text and p.text.strip())


def _lire_texte(chemin: Path) -> str:
    octets = chemin.read_bytes()
    try:
        return octets.decode("utf-8")
    except UnicodeDecodeError:
        return octets.decode("latin-1")


def extraire_texte_cv(chemin: str | Path) -> str:
    chemin = Path(chemin)
    extension = chemin.suffix.lower()
    if extension not in EXTENSIONS_ACCEPTEES:
        raise ValueError(
            f"format non pris en charge : {extension or 'inconnu'} "
            "(acceptés : PDF, DOCX, TXT, MD)"
        )
    if not chemin.exists():
        raise ValueError("fichier introuvable")
    if extension == ".pdf":
        try:
            return _lire_pdf(chemin)
        except Exception as exc:
            raise ValueError(f"lecture PDF impossible ({type(exc).__name__})") from exc
    if extension == ".docx":
        try:
            return _lire_docx(chemin)
        except Exception as exc:
            raise ValueError(f"lecture DOCX impossible ({type(exc).__name__})") from exc
    return _lire_texte(chemin)


def extraire_cv(chemin: str | Path) -> str:
    """Extrait et normalise un CV en Markdown ; lève ValueError si inutilisable."""
    texte = extraire_texte_cv(chemin)
    compact = "".join(texte.split())
    if len(compact) < MIN_CARACTERES:
        raise ValueError(
            f"CV vide ou trop court ({len(compact)} caractères utiles, "
            f"{MIN_CARACTERES} minimum)."
        )
    return normaliser_cv_markdown(texte)
