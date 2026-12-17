from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.documents.modeles import BlocLettre, DocumentLettre

_TYPES_BLOCS = ("objet", "introduction", "corps", "conclusion", "formule", "sources")
_RE_SOURCES = re.compile(
    r"^(?:#{1,6}\s*sources\s*:?|\*\*sources\*\*\s*:?|sources\s*:)\s*$", re.IGNORECASE
)
_RE_SOURCES_PREFIXE = re.compile(
    r"^(?:#{1,6}\s*|\*\*\s*)?sources(?:\s*\*\*)?\s*:\s*(?P<reste>.+)$", re.IGNORECASE
)
_RE_MARQUEUR_BLOC = re.compile(
    r"^<!--[ \t]*bloc[ \t]+(?P<id>\S+)[ \t]+(?P<type>\S+)[ \t]*-->[ \t]*$", re.MULTILINE
)
_RE_MOTS = re.compile(r"[0-9A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’\-][0-9A-Za-zÀ-ÖØ-öø-ÿ]+)*")
_FORMULES = ("cordialement", "sincèrement", "bien à vous")


def _decouper_paragraphes(texte: str) -> list[str]:
    texte = (texte or "").replace("\r\n", "\n").replace("\r", "\n")
    paragraphes: list[str] = []
    courant: list[str] = []
    for ligne in texte.split("\n"):
        if ligne.strip():
            courant.append(ligne.rstrip())
        elif courant:
            paragraphes.append("\n".join(courant).strip())
            courant = []
    if courant:
        paragraphes.append("\n".join(courant).strip())
    return paragraphes


def analyser_lettre(
    texte: str, offre_id: str, titre_offre: str = "", template: str = "classique"
) -> DocumentLettre:
    """Parse la sortie LLM ou le Markdown d'une lettre en blocs ordonnés B1..Bn.

    Les commentaires HTML `<!-- bloc B2 corps -->` émis par `lettre_vers_markdown`
    restaurent exactement ids, types et textes ; sans marqueur, les types sont inférés.
    """
    normalise = (texte or "").replace("\r\n", "\n").replace("\r", "\n")
    marqueurs = list(_RE_MARQUEUR_BLOC.finditer(normalise))
    if marqueurs:
        blocs: list[BlocLettre] = []
        for index, marqueur in enumerate(marqueurs):
            debut = marqueur.end()
            if normalise[debut : debut + 1] == "\n":
                debut += 1
            fin = (
                marqueurs[index + 1].start()
                if index + 1 < len(marqueurs)
                else len(normalise)
            )
            contenu = normalise[debut:fin]
            if index + 1 < len(marqueurs):
                if contenu.endswith("\n\n"):
                    contenu = contenu[:-2]
                elif contenu.endswith("\n"):
                    contenu = contenu[:-1]
            elif contenu.endswith("\n"):
                contenu = contenu[:-1]
            blocs.append(
                BlocLettre(
                    id=marqueur.group("id"),
                    type=marqueur.group("type"),  # type: ignore[arg-type]
                    texte=contenu,
                )
            )
        return DocumentLettre(
            offre_id=offre_id,
            titre_offre=titre_offre,
            template=template,
            version=1,
            blocs=blocs,
        )

    lignes = normalise.split("\n")
    lignes_filtrees: list[str] = []
    for ligne in lignes:
        nue = ligne.strip()
        # Seul le titre H1 de la lettre est ignoré ; un titre de sources est conservé.
        if (
            ligne.lstrip().startswith("# ")
            and not _RE_SOURCES.match(nue)
            and not _RE_SOURCES_PREFIXE.match(nue)
        ):
            continue
        lignes_filtrees.append(ligne)
    paragraphes = _decouper_paragraphes("\n".join(lignes_filtrees))

    bruts: list[tuple[str, str]] = []  # (type ou "", texte)
    dans_sources = False
    for paragraphe in paragraphes:
        if dans_sources:
            bruts.append(("sources", paragraphe))
            continue
        lignes_paragraphe = paragraphe.split("\n")
        premiere_ligne = lignes_paragraphe[0].strip()
        reste = "\n".join(lignes_paragraphe[1:]).strip()
        if _RE_SOURCES.match(premiere_ligne):
            dans_sources = True
            if reste:
                bruts.append(("sources", reste))
            continue
        correspondance = _RE_SOURCES_PREFIXE.match(premiere_ligne)
        if correspondance and correspondance.group("reste"):
            bruts.append(("sources", paragraphe))
            dans_sources = True
            continue
        bruts.append(("", paragraphe))

    types: list[str] = [typ for typ, _ in bruts]
    textes: list[str] = [txt for _, txt in bruts]

    # Objet : premier bloc commençant par Objet.
    for i, txt in enumerate(textes):
        if types[i] == "" and txt.lstrip().lower().startswith("objet"):
            types[i] = "objet"
            break
    # Introduction : premier bloc commençant par Madame / Monsieur.
    for i, txt in enumerate(textes):
        if types[i] == "" and re.match(r"^\s*(madame|monsieur)\b", txt, re.IGNORECASE):
            types[i] = "introduction"
            break
    # Formule : dernier paragraphe de politesse.
    index_formule = -1
    for i in range(len(textes) - 1, -1, -1):
        if types[i] in ("sources", "objet", "introduction"):
            continue
        bas = textes[i].lower()
        if any(formule in bas for formule in _FORMULES):
            types[i] = "formule"
            index_formule = i
        break
    # Conclusion : bloc juste avant la formule.
    if index_formule > 0:
        precedent = index_formule - 1
        if types[precedent] == "":
            types[precedent] = "conclusion"
    for i in range(len(types)):
        if types[i] == "":
            types[i] = "corps"

    blocs = [
        BlocLettre(id=f"B{index}", type=typ, texte=txt)
        for index, (typ, txt) in enumerate(zip(types, textes), start=1)
    ]
    return DocumentLettre(
        offre_id=offre_id,
        titre_offre=titre_offre,
        template=template,
        version=1,
        blocs=blocs,
    )


def compter_mots_lettre(doc: DocumentLettre) -> int:
    """Compte les mots de la lettre hors blocs `sources`.

    Un mot est une suite de lettres/chiffres, éventuellement liée par une
    apostrophe ou un tiret (ex. `d'adaptation` ou `temps-plein` = 1 mot).
    """
    total = 0
    for bloc in doc.blocs:
        if bloc.type == "sources":
            continue
        total += len(_RE_MOTS.findall(bloc.texte))
    return total


def lettre_vers_markdown(doc: DocumentLettre) -> str:
    """Restitue la lettre en Markdown lisible, avec un marqueur discret par bloc."""
    entete = f"# Lettre - {doc.offre_id} - {doc.titre_offre}"
    morceaux = [entete]
    for bloc in doc.blocs:
        morceaux.append(f"<!-- bloc {bloc.id} {bloc.type} -->\n{bloc.texte}")
    return "\n\n".join(morceaux) + "\n"


def _trouver_bloc(doc: DocumentLettre, bloc_id: Any) -> BlocLettre:
    if not isinstance(bloc_id, str) or not bloc_id:
        raise ValueError("bloc_id manquant ou invalide")
    for bloc in doc.blocs:
        if bloc.id == bloc_id:
            return bloc
    raise ValueError(f"bloc inconnu: {bloc_id}")


def _prochain_id(doc: DocumentLettre) -> str:
    numeros = [
        int(correspondance.group(1))
        for bloc in doc.blocs
        if (correspondance := re.fullmatch(r"B(\d+)", bloc.id))
    ]
    return f"B{max(numeros, default=0) + 1}"


def appliquer_operations_lettre(
    doc: DocumentLettre, operations: list[dict[str, Any]]
) -> tuple[DocumentLettre, list[str]]:
    """Applique des opérations atomiquement sur une copie profonde de la lettre.

    Lève ValueError sans modifier l'original si une opération échoue.
    """
    if not isinstance(operations, list):
        raise ValueError("operations doit être une liste")  # noqa: TRY004
    copie = doc.model_copy(deep=True)
    journal: list[str] = []
    for index, operation in enumerate(operations, start=1):
        if not isinstance(operation, dict):
            raise ValueError(f"opération {index}: objet attendu")  # noqa: TRY004
        nom = operation.get("op")
        if nom == "remplacer_texte":
            bloc = _trouver_bloc(copie, operation.get("bloc_id"))
            ancien = operation.get("ancien")
            nouveau = operation.get("nouveau")
            if not isinstance(ancien, str) or not ancien:
                raise ValueError(f"opération {index}: ancien doit être une chaîne non vide")
            if not isinstance(nouveau, str):
                raise ValueError(f"opération {index}: nouveau doit être une chaîne")
            occurrences = bloc.texte.count(ancien)
            if occurrences == 0:
                raise ValueError(f"opération {index}: texte introuvable dans {bloc.id}")
            if occurrences > 1:
                raise ValueError(
                    f"opération {index}: texte ambigu ({occurrences} occurrences) dans {bloc.id}"
                )
            bloc.texte = bloc.texte.replace(ancien, nouveau, 1)
            journal.append(f"remplacement dans {bloc.id}: {ancien!r} -> {nouveau!r}")
        elif nom == "reecrire_bloc":
            bloc = _trouver_bloc(copie, operation.get("bloc_id"))
            texte = operation.get("texte")
            if not isinstance(texte, str):
                raise ValueError(f"opération {index}: texte doit être une chaîne")
            bloc.texte = texte
            journal.append(f"réécriture du bloc {bloc.id}")
        elif nom == "inserer_bloc":
            texte = operation.get("texte")
            if not isinstance(texte, str):
                raise ValueError(f"opération {index}: texte doit être une chaîne")
            type_bloc = operation.get("type", "corps")
            if type_bloc is None:
                type_bloc = "corps"
            if not isinstance(type_bloc, str) or type_bloc not in _TYPES_BLOCS:
                raise ValueError(f"opération {index}: type de bloc invalide: {type_bloc!r}")
            apres = operation.get("apres_bloc_id")
            nouveau_bloc = BlocLettre(
                id=_prochain_id(copie),
                type=type_bloc,  # type: ignore[arg-type]
                texte=texte,
            )
            if apres is None:
                copie.blocs.append(nouveau_bloc)
            else:
                reference = _trouver_bloc(copie, apres)
                position = copie.blocs.index(reference) + 1
                copie.blocs.insert(position, nouveau_bloc)
            journal.append(f"insertion du bloc {nouveau_bloc.id} ({type_bloc})")
        elif nom == "supprimer_bloc":
            bloc = _trouver_bloc(copie, operation.get("bloc_id"))
            if len(copie.blocs) <= 1:
                raise ValueError(f"opération {index}: impossible de supprimer le dernier bloc")
            copie.blocs.remove(bloc)
            journal.append(f"suppression du bloc {bloc.id}")
        elif nom == "deplacer_bloc":
            bloc = _trouver_bloc(copie, operation.get("bloc_id"))
            position = operation.get("position")
            if isinstance(position, bool) or not isinstance(position, int):
                raise ValueError(f"opération {index}: position doit être un entier")
            if not (0 <= position < len(copie.blocs)):
                raise ValueError(
                    f"opération {index}: position {position} hors bornes (0..{len(copie.blocs) - 1})"
                )
            copie.blocs.remove(bloc)
            copie.blocs.insert(position, bloc)
            journal.append(f"déplacement du bloc {bloc.id} à la position {position}")
        else:
            raise ValueError(f"opération {index}: opération inconnue: {nom!r}")
    return copie, journal


def ecrire_document_lettre(doc: DocumentLettre, chemin: Path) -> Path:
    """Écrit la lettre structurée en JSON UTF-8 indenté."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(
        json.dumps(doc.model_dump(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return chemin


def lire_document_lettre(chemin: Path) -> DocumentLettre:
    """Lit et valide une lettre structurée depuis un JSON UTF-8."""
    return DocumentLettre.model_validate_json(Path(chemin).read_text(encoding="utf-8"))
