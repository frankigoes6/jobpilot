from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from src.documents.modeles import (
    DocumentCV,
    ElementCV,
    ModuleCV,
    TypeModuleCV,
)

_CHAMPS_MODIFIABLES = (
    "titre",
    "sous_titre",
    "organisation",
    "lieu",
    "dates",
    "description",
    "puces",
)


def _slug_ascii(texte: str) -> str:
    """Convertit un titre en slug ASCII minuscule stable."""
    texte = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode()
    texte = re.sub(r"[^a-z0-9]+", "-", texte.lower()).strip("-")
    return texte or "module"


def _sans_accents(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode()
    return texte.lower()


def _type_module(titre: str) -> TypeModuleCV:
    """Infère le type d'un module à partir de son titre."""
    t = _sans_accents(titre)
    if "contact" in t:
        return "contacts"
    if "profil" in t:
        return "profil"
    if "langue" in t:
        return "langues"
    if "competence" in t or "savoir" in t:
        return "competences"
    if "diplome" in t or "certification" in t:
        return "certifications"
    if "formation" in t or "education" in t:
        return "formation"
    if "experience" in t or "emploi" in t or "stage" in t:
        return "experiences"
    if "projet" in t or "realisation" in t:
        return "projets"
    if "interet" in t or "centre" in t or "loisir" in t:
        return "interets"
    return "autre"


def analyser_cv_markdown(markdown: str) -> DocumentCV:
    """Parse le format Markdown du CV (sections `## ...`) sans perdre de contenu.

    Chaque ligne non vide d'une section devient un élément structuré
    (`<module_id>-eN`). Pour les compétences, une ligne `Titre : détail` est
    découpée en titre et description, le rendu réinsérant ` : `.
    """
    texte = (markdown or "").replace("\r\n", "\n").replace("\r", "\n")
    titre = ""
    preambule: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    for brute in texte.split("\n"):
        ligne = brute.strip()
        if not ligne:
            continue
        if ligne.startswith("## "):
            sections.append((ligne[3:].strip(), []))
        elif ligne.startswith("# "):
            if not titre:
                titre = ligne[2:].strip()
        elif sections:
            sections[-1][1].append(ligne)
        else:
            preambule.append(ligne)

    modules: list[ModuleCV] = []
    compteurs: dict[str, int] = {}
    for ordre, (titre_module, lignes) in enumerate(sections):
        base = _slug_ascii(titre_module)
        compteurs[base] = compteurs.get(base, 0) + 1
        module_id = base if compteurs[base] == 1 else f"{base}-{compteurs[base]}"
        type_module = _type_module(titre_module)
        elements: list[ElementCV] = []
        for numero, ligne in enumerate(lignes, start=1):
            element_id = f"{module_id}-e{numero}"
            if type_module == "competences" and " : " in ligne:
                titre_e, description_e = ligne.split(" : ", 1)
                elements.append(
                    ElementCV(
                        id=element_id,
                        titre=titre_e.strip(),
                        description=description_e.strip(),
                    )
                )
            else:
                elements.append(ElementCV(id=element_id, titre=ligne))
        modules.append(
            ModuleCV(
                id=module_id,
                type=type_module,
                titre=titre_module,
                visible=True,
                ordre=ordre,
                elements=elements,
            )
        )
    return DocumentCV(titre=titre, nom="", coordonnees=preambule, modules=modules)


def _texte_element(element: ElementCV) -> str:
    morceaux = [
        element.titre,
        element.sous_titre,
        element.organisation,
        element.lieu,
        element.dates,
        element.description,
        *element.puces,
    ]
    return " ".join(morceaux)


def reordonner_competences(doc: DocumentCV, mots_offre: Iterable[str]) -> DocumentCV:
    """Place en tête les compétences contenant un mot de l'offre, ordre relatif conservé."""
    mots: set[str] = set()
    for item in mots_offre or ():
        normalise = re.sub(r"[^a-z0-9]+", " ", _sans_accents(str(item))).strip()
        for mot in normalise.split():
            mots.add(mot)
    copie = doc.model_copy(deep=True)
    if not mots:
        return copie
    motifs = [
        re.compile(rf"(?<![a-z0-9]){re.escape(mot)}(?![a-z0-9])") for mot in mots
    ]

    def cle(element: ElementCV) -> int:
        texte = _sans_accents(_texte_element(element))
        return 0 if any(motif.search(texte) for motif in motifs) else 1

    for module in copie.modules:
        if module.type == "competences":
            module.elements = sorted(module.elements, key=cle)
    return copie


def _trouver_module(doc: DocumentCV, module_id: Any) -> ModuleCV:
    if not isinstance(module_id, str) or not module_id:
        raise ValueError("module_id manquant ou invalide")
    for module in doc.modules:
        if module.id == module_id:
            return module
    raise ValueError(f"module inconnu: {module_id}")


def _trouver_element(module: ModuleCV, element_id: Any) -> ElementCV:
    if not isinstance(element_id, str) or not element_id:
        raise ValueError("element_id manquant ou invalide")
    for element in module.elements:
        if element.id == element_id:
            return element
    raise ValueError(f"élément inconnu: {element_id} dans le module {module.id}")


def appliquer_operations_cv(
    doc: DocumentCV, operations: list[dict[str, Any]]
) -> tuple[DocumentCV, list[str]]:
    """Applique des opérations atomiquement sur une copie profonde du CV.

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
        if nom in ("activer_module", "desactiver_module"):
            module = _trouver_module(copie, operation.get("module_id"))
            module.visible = nom == "activer_module"
            journal.append(
                f"{'activation' if module.visible else 'désactivation'} du module {module.id}"
            )
        elif nom == "reordonner_modules":
            module_ids = operation.get("module_ids")
            if not isinstance(module_ids, list) or not all(
                isinstance(mid, str) for mid in module_ids
            ):
                raise ValueError(f"opération {index}: module_ids doit être une liste de chaînes")
            existants = [module.id for module in copie.modules]
            if sorted(module_ids) != sorted(existants):
                raise ValueError(
                    f"opération {index}: module_ids doit être une permutation exacte des modules"
                )
            par_id = {module.id: module for module in copie.modules}
            for ordre, module_id in enumerate(module_ids):
                par_id[module_id].ordre = ordre
            journal.append("réordonnancement des modules: " + ", ".join(module_ids))
        elif nom == "modifier_element":
            module = _trouver_module(copie, operation.get("module_id"))
            element = _trouver_element(module, operation.get("element_id"))
            champs = operation.get("champs")
            if not isinstance(champs, dict) or not champs:
                raise ValueError(f"opération {index}: champs doit être un objet non vide")
            for cle, valeur in champs.items():
                if cle not in _CHAMPS_MODIFIABLES:
                    raise ValueError(f"opération {index}: champ non autorisé: {cle}")
                if cle == "puces":
                    if not isinstance(valeur, list) or not all(
                        isinstance(item, str) for item in valeur
                    ):
                        raise ValueError(f"opération {index}: puces doit être une liste de chaînes")
                elif not isinstance(valeur, str):
                    raise ValueError(f"opération {index}: le champ {cle} doit être une chaîne")
            for cle, valeur in champs.items():
                setattr(element, cle, list(valeur) if cle == "puces" else valeur)
            journal.append(f"modification de l'élément {element.id}")
        elif nom == "modifier_titre":
            titre = operation.get("titre")
            if not isinstance(titre, str):
                raise ValueError(f"opération {index}: titre doit être une chaîne")
            module_id = operation.get("module_id")
            if module_id is None:
                copie.titre = titre
                journal.append("titre du document modifié")
            else:
                module = _trouver_module(copie, module_id)
                module.titre = titre
                journal.append(f"titre du module {module.id} modifié")
        else:
            raise ValueError(f"opération {index}: opération inconnue: {nom!r}")
    return copie, journal


def ecrire_document_cv(doc: DocumentCV, chemin: Path) -> Path:
    """Écrit le CV structuré en JSON UTF-8 indenté."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(
        json.dumps(doc.model_dump(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return chemin


def lire_document_cv(chemin: Path) -> DocumentCV:
    """Lit et valide un CV structuré depuis un JSON UTF-8."""
    return DocumentCV.model_validate_json(Path(chemin).read_text(encoding="utf-8"))
