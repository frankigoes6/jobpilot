from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from src.schemas import PassageDoc


class DenseIndex:
    """Index dense minimal : matrice normalisée + similarité cosinus."""

    def __init__(self, passage_ids: list[str], vecteurs: np.ndarray, modele: str) -> None:
        if vecteurs.ndim != 2:
            raise ValueError("vecteurs doit être une matrice 2D")
        self.passage_ids = passage_ids
        self.vecteurs = vecteurs.astype(np.float32)
        self.modele = modele
        self._normaliser()

    def _normaliser(self) -> None:
        normes = np.linalg.norm(self.vecteurs, axis=1, keepdims=True)
        normes[normes == 0] = 1.0
        self.vecteurs = self.vecteurs / normes

    def search(self, requete: np.ndarray, k: int = 50) -> list[tuple[int, float]]:
        vecteur = np.asarray(requete, dtype=np.float32).reshape(-1)
        norme = np.linalg.norm(vecteur) or 1.0
        scores = self.vecteurs @ (vecteur / norme)
        ordre = np.argsort(-scores)[:k]
        return [(int(index), float(scores[index])) for index in ordre]

    def save(self, dossier: Path, passages: list[PassageDoc]) -> None:
        dossier.mkdir(parents=True, exist_ok=True)
        empreinte = self.empreinte(passages)
        # Nom content-addressed : évite les conflits de synchronisation (iCloud)
        # et permet de vérifier que l'index correspond bien au corpus.
        nom = f"embeddings_{empreinte}.npy"
        np.save(dossier / nom, self.vecteurs)
        (dossier / "passage_ids.json").write_text(
            json.dumps(self.passage_ids, ensure_ascii=False), encoding="utf-8"
        )
        (dossier / "embeddings_meta.json").write_text(
            json.dumps(
                {
                    "modele": self.modele,
                    "n_passages": len(self.passage_ids),
                    "dimension": int(self.vecteurs.shape[1]),
                    "empreinte_passages": empreinte,
                    "fichier": nom,
                },
                indent=1,
            ),
            encoding="utf-8",
        )

    @staticmethod
    def empreinte(passages: list[PassageDoc]) -> str:
        contenu = json.dumps(
            [(p.id, p.texte) for p in passages], ensure_ascii=False
        ).encode()
        return hashlib.sha256(contenu).hexdigest()[:16]

    @classmethod
    def load(cls, dossier: Path) -> DenseIndex:
        meta_path = dossier / "embeddings_meta.json"
        if not meta_path.exists():
            raise FileNotFoundError(
                f"Index absent dans {dossier}. Lance : uv run python scripts/build_corpus.py"
            )
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        fichier = dossier / meta.get("fichier", "embeddings.npy")
        if not fichier.exists():
            raise FileNotFoundError(
                f"{fichier} manquant. Relance : uv run python scripts/build_corpus.py"
            )
        vecteurs = np.load(fichier)
        ids_path = dossier / "passage_ids.json"
        if ids_path.exists():
            ids = json.loads(ids_path.read_text(encoding="utf-8"))
        else:
            # Compatibilité avec les index construits avant passage_ids.json :
            # le corpus était alors dans le dossier voisin.
            passages = [
                json.loads(ligne)
                for ligne in (dossier.parent / "corpus" / "passages.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
                if ligne.strip()
            ]
            ids = [passage["id"] for passage in passages]
        if len(ids) != meta["n_passages"]:
            raise ValueError("Index incohérent avec le corpus : relance build_corpus.py")
        return cls(ids, vecteurs, meta["modele"])
