from __future__ import annotations

from src.schemas import PassageDoc


def normaliser_cv_markdown(texte: str) -> str:
    """Normalise un CV brut en Markdown exploitable par sections_markdown."""
    texte = (texte or "").replace("\r\n", "\n").replace("\r", "\n")
    lignes = [ligne.rstrip() for ligne in texte.split("\n")]
    if any(ligne.lstrip().startswith("## ") for ligne in lignes):
        return "\n".join(lignes)

    contenu = "\n".join(lignes).strip()
    if not contenu:
        return "# CV\n\n## CV\n"

    lignes_contenu = contenu.split("\n")
    premiere = lignes_contenu[0].strip()
    if premiere.startswith("# "):
        entete = premiere
        corps = "\n".join(lignes_contenu[1:]).strip()
    else:
        entete = "# CV"
        corps = contenu
    if not corps:
        return f"{entete}\n\n## CV\n"
    return f"{entete}\n\n## CV\n\n{corps}\n"


def passages_cv(texte_ou_markdown: str) -> list[PassageDoc]:
    """Découpe un CV Markdown en passages citables CV§n (logique du corpus)."""
    from src.rag.corpus import sections_markdown

    _, sections = sections_markdown(texte_ou_markdown)
    passages: list[PassageDoc] = []
    for numero, (section, contenu) in enumerate(sections, start=1):
        texte = f"CV - {section}. {contenu}"
        passages.append(
            PassageDoc(
                id=f"CV§{numero}",
                doc_id="CV",
                doc_type="cv",
                offre_id="",
                section=section,
                numero=numero,
                texte=texte,
                tokens_estimes=max(1, len(texte) // 4),
            )
        )
    return passages
