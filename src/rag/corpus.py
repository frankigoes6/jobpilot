from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.schemas import Offre, PassageDoc


def inferer_contrat(offre: Offre) -> str:
    texte = f"{offre.titre} {offre.description}".lower()
    if "alternance" in texte or "apprentissage" in texte or "professionnalisation" in texte:
        return "Alternance"
    if "stage" in texte:
        return "Stage"
    if "cdi" in texte:
        return "CDI"
    if "cdd" in texte:
        return "CDD"
    return offre.contrat or "Non précisé"


def decouper(texte: str, max_chars: int = 900, overlap: int = 150) -> list[str]:
    """Découpe en morceaux de ~max_chars, en coupant de préférence à la phrase."""
    texte = re.sub(r"\s+", " ", texte or "").strip()
    if not texte:
        return []
    if len(texte) <= max_chars:
        return [texte]

    morceaux: list[str] = []
    debut = 0
    while debut < len(texte):
        fin = min(len(texte), debut + max_chars)
        if fin < len(texte):
            coupe = texte.rfind(". ", debut, fin)
            if coupe > debut + max_chars // 2:
                fin = coupe + 1
        morceau = texte[debut:fin].strip()
        if morceau:
            morceaux.append(morceau)
        if fin >= len(texte):
            break
        debut = max(fin - overlap, debut + 1)
    return morceaux


def sections_markdown(texte: str) -> tuple[str, list[tuple[str, str]]]:
    """Retourne (titre, [(section, contenu)]) d'un document Markdown."""
    lignes = texte.splitlines()
    titre = ""
    sections: list[tuple[str, list[str]]] = []
    courant = "presentation"
    tampon: list[str] = []

    for ligne in lignes:
        if ligne.startswith("# ") and not titre:
            titre = ligne[2:].strip()
        elif ligne.startswith("## "):
            if any(l.strip() for l in tampon):
                sections.append((courant, tampon))
            courant = ligne[3:].strip()
            tampon = []
        else:
            tampon.append(ligne)
    if any(l.strip() for l in tampon):
        sections.append((courant, tampon))

    return titre, [
        (section, re.sub(r"\s+", " ", " ".join(lignes_section)).strip())
        for section, lignes_section in sections
        if re.sub(r"\s+", " ", " ".join(lignes_section)).strip()
    ]


def construire_passages(
    offres: list[Offre],
    fiches_dir: Path,
    cv_path: Path,
    max_chars: int = 900,
    overlap: int = 150,
) -> tuple[list[PassageDoc], list[dict[str, Any]]]:
    passages: list[PassageDoc] = []
    docs: list[dict[str, Any]] = []

    # Offres, ordre stable
    for position, offre in enumerate(sorted(offres, key=lambda o: o.source_id), start=1):
        code = f"O{position:03d}"
        contrat = inferer_contrat(offre)
        docs.append(
            {
                "doc_id": code,
                "type": "offre",
                "titre": offre.titre,
                "entreprise": offre.entreprise,
                "ville": offre.ville,
                "contrat": contrat,
                "salaire": offre.salaire,
                "url": offre.url,
                "source_id": offre.source_id,
                "source": offre.source,
            }
        )

        numero = 0
        presentation = (
            f"Offre {code}. {offre.titre}. Entreprise : {offre.entreprise or 'non précisée'}. "
            f"Ville : {offre.ville or 'non précisée'}. Contrat : {contrat}. "
            f"Salaire : {offre.salaire or 'non précisé'}."
        )
        numero += 1
        passages.append(
            PassageDoc(
                id=f"{code}§{numero}",
                doc_id=code,
                doc_type="offre",
                offre_id=offre.id,
                section="presentation",
                numero=numero,
                texte=presentation,
                tokens_estimes=max(1, len(presentation) // 4),
            )
        )
        for morceau in decouper(offre.description, max_chars, overlap):
            numero += 1
            passages.append(
                PassageDoc(
                    id=f"{code}§{numero}",
                    doc_id=code,
                    doc_type="offre",
                    offre_id=offre.id,
                    section="description",
                    numero=numero,
                    texte=morceau,
                    tokens_estimes=max(1, len(morceau) // 4),
                )
            )

    # Fiches métiers
    for fichier in sorted(fiches_dir.glob("*.md")):
        code = fichier.stem.split("_")[0]
        titre, sections = sections_markdown(fichier.read_text(encoding="utf-8"))
        docs.append({"doc_id": code, "type": "fiche", "titre": titre or fichier.stem})
        for numero, (section, contenu) in enumerate(sections, start=1):
            texte = f"{titre} — {section}. {contenu}" if titre else contenu
            passages.append(
                PassageDoc(
                    id=f"{code}§{numero}",
                    doc_id=code,
                    doc_type="fiche",
                    section=section,
                    numero=numero,
                    texte=texte,
                    tokens_estimes=max(1, len(texte) // 4),
                )
            )

    # CV
    if cv_path.exists():
        titre, sections = sections_markdown(cv_path.read_text(encoding="utf-8"))
        docs.append({"doc_id": "CV", "type": "cv", "titre": titre or "CV"})
        for numero, (section, contenu) in enumerate(sections, start=1):
            texte = f"CV — {section}. {contenu}"
            passages.append(
                PassageDoc(
                    id=f"CV§{numero}",
                    doc_id="CV",
                    doc_type="cv",
                    section=section,
                    numero=numero,
                    texte=texte,
                    tokens_estimes=max(1, len(texte) // 4),
                )
            )

    return passages, docs


def sauver_corpus(
    passages: list[PassageDoc], docs: list[dict[str, Any]], dossier: Path
) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    with (dossier / "passages.jsonl").open("w", encoding="utf-8") as handle:
        for passage in passages:
            handle.write(passage.model_dump_json() + "\n")
    (dossier / "docs.json").write_text(
        json.dumps({"docs": docs}, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def charger_corpus(dossier: Path) -> tuple[list[PassageDoc], list[dict[str, Any]]]:
    passages = [
        PassageDoc.model_validate_json(ligne)
        for ligne in (dossier / "passages.jsonl").read_text(encoding="utf-8").splitlines()
        if ligne.strip()
    ]
    docs = json.loads((dossier / "docs.json").read_text(encoding="utf-8"))["docs"]
    return passages, docs


def charger_snapshot(path: Path) -> list[Offre]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Offre.model_validate(offre) for offre in data["offres"]]
