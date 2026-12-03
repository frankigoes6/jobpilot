#!/usr/bin/env python3
"""Génère .env à partir de .env.example et des fichiers de clés locaux.

Ne jamais afficher une clé : seuls le nom de la variable et sa longueur sortent.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rtf_texte(path: Path) -> str:
    try:
        out = subprocess.run(
            ["textutil", "-convert", "txt", "-stdout", str(path)],
            capture_output=True,
            check=False,
            text=True,
            timeout=10,
        )
        if out.returncode == 0:
            return out.stdout
    except (FileNotFoundError, subprocess.SubprocessError):
        pass
    texte = path.read_text(errors="ignore")
    texte = re.sub(r"\\'[0-9a-f]{2}", " ", texte)
    texte = re.sub(r"\\[a-zA-Z]+-?\d* ?", " ", texte)
    return texte.replace("{", "").replace("}", "")


def extraire(motifs: list[Path], regex: str) -> str | None:
    for path in motifs:
        if not path.exists():
            continue
        match = re.search(regex, rtf_texte(path))
        if match:
            return match.group(0).strip()
    return None


def fichiers(motif: str) -> list[Path]:
    return sorted(ROOT.glob(motif)) + sorted(ROOT.glob(f"**/{motif}"))


def main() -> int:
    oc = extraire(fichiers("*cle*OC*.rtf") + fichiers("*opencode*.rtf"), r"oc_sk_[A-Za-z0-9_\-]+")
    jooble = extraire(
        fichiers("*jooble*.rtf"),
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
    )

    exemple = ROOT / ".env.example"
    if not exemple.exists():
        print("❌ .env.example introuvable")
        return 1

    lignes = []
    for ligne in exemple.read_text(encoding="utf-8").splitlines():
        if ligne.startswith("OPENCODE_API_KEY=") and oc:
            ligne = f"OPENCODE_API_KEY={oc}"
        if ligne.startswith("JOOBLE_API_KEY=") and jooble:
            ligne = f"JOOBLE_API_KEY={jooble}"
        lignes.append(ligne)

    cible = ROOT / ".env"
    cible.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    os.chmod(cible, 0o600)

    print(f"✅ .env écrit ({cible})")
    print(f"   OPENCODE_API_KEY : {'ok' if oc else 'MANQUANTE'} ({len(oc or '')} car.)")
    print(f"   JOOBLE_API_KEY   : {'ok' if jooble else 'MANQUANTE'} ({len(jooble or '')} car.)")
    if not oc:
        print("   ⚠️ dépose un fichier *cle*OC*.rtf ou renseigne .env à la main.")
    return 0 if oc else 1


if __name__ == "__main__":
    raise SystemExit(main())
