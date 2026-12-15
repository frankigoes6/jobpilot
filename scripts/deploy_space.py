#!/usr/bin/env python3
"""Prépare le staging et déploie JobPilot sur un Space Hugging Face (SDK Gradio)."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ROOT = Path(__file__).resolve().parents[1]
STAGING_DEFAUT = ROOT / "out" / "space"
REPO_ID_DEFAUT = "TwoNests/jobpilot"
SDK_VERSION = "6.33.1"
TAILLE_MAX_OCTETS = 50 * 1024 * 1024

ENV_UI_USER = "JOBPILOT_UI_USER"
ENV_UI_PASSWORD = "JOBPILOT_UI_PASSWORD"
SECRET_OPENCODE_API_KEY = "OPENCODE_API_KEY"

FICHIERS_RACINE = ("app.py",)
FICHIER_PIPELINE = "configs/pipeline.yaml"
DOSSIERS_A_COPIER = (
    "src",
    "data/corpus",
    "data/index",
    "data/snapshot",
    "data/cv",
    "data/suivi",
)

REQUIREMENTS = """httpx>=0.27
pydantic>=2.7
pydantic-settings>=2.3
python-docx>=1.1
openpyxl>=3.1
pyyaml>=6.0
typer>=0.12
rich>=13.7
numpy>=2.4.6
gradio==6.33.1
pypdf==7.4.0
"""

README = f"""---
title: JobPilot
emoji: "💼"
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: {SDK_VERSION}
app_file: app.py
pinned: false
license: mit
short_description: "Assistant de candidature mesuré (RAG, agent, suivi)"
---

# JobPilot

Assistant de candidature mesuré : recherche d'offres d'emploi, RAG hybride
(BM25 + embeddings denses), agent à outils, génération de lettre de motivation
et suivi Excel.

Accès protégé par identifiant/mot de passe fournis au jury.

Stack : Gradio {SDK_VERSION}, OpenCode (LLM + embeddings), pypdf, openpyxl,
python-docx.

L'état des conversations est stocké côté navigateur (localStorage via
`gr.BrowserState`). Aucun stockage persistant n'est fait sur le Space : la
sandbox `out/ui/` est éphémère.
"""


def _ignorer(dossier: str, noms: list[str]) -> set[str]:
    return {
        nom for nom in noms if nom == "__pycache__" or nom.endswith((".pyc", ".tmp"))
    }


def _valider_destination(destination: Path) -> None:
    cible = destination.resolve()
    racine = ROOT.resolve()
    if cible == racine or racine.is_relative_to(cible):
        raise SystemExit(
            f"Destination refusée (dépôt ou parent du dépôt) : {destination}"
        )
    if cible.is_relative_to(racine):
        dossier_out = racine / "out"
        if cible == dossier_out or not cible.is_relative_to(dossier_out):
            raise SystemExit(
                f"Destination refusée (hors de out/) : {destination} ; utilisez out/space"
            )


def construire_staging(destination: Path | None = None) -> Path:
    """Reconstruit un dossier staging propre prêt à être uploadé sur le Space."""
    destination = Path(destination) if destination is not None else STAGING_DEFAUT
    _valider_destination(destination)
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)

    for nom in FICHIERS_RACINE:
        shutil.copy2(ROOT / nom, destination / nom)
    pipeline = destination / FICHIER_PIPELINE
    pipeline.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / FICHIER_PIPELINE, pipeline)
    for dossier in DOSSIERS_A_COPIER:
        shutil.copytree(ROOT / dossier, destination / dossier, ignore=_ignorer)
    (destination / "requirements.txt").write_text(REQUIREMENTS, encoding="utf-8")
    (destination / "README.md").write_text(README, encoding="utf-8")

    if any(p.name == ".env" or p.name.startswith(".env.") for p in destination.rglob("*")):
        raise RuntimeError("Fichier .env détecté dans le staging : déploiement refusé.")
    taille = sum(p.stat().st_size for p in destination.rglob("*") if p.is_file())
    if taille > TAILLE_MAX_OCTETS:
        raise RuntimeError(
            f"Staging trop volumineux : {taille / 1_048_576:.1f} Mo "
            f"(max {TAILLE_MAX_OCTETS // 1_048_576} Mo)"
        )
    return destination


def _resume(staging: Path) -> str:
    fichiers = [p for p in staging.rglob("*") if p.is_file()]
    taille = sum(p.stat().st_size for p in fichiers)
    racine = ", ".join(
        sorted(p.name + ("/" if p.is_dir() else "") for p in staging.iterdir())
    )
    return (
        f"Staging : {staging}\n"
        f"Fichiers : {len(fichiers)} | Taille : {taille / 1_048_576:.2f} Mo\n"
        f"Racine : {racine}"
    )


def _masquer(texte: str, valeurs: list[str]) -> str:
    for valeur in valeurs:
        if valeur:
            texte = texte.replace(valeur, "***")
    return texte


def _secrets() -> dict[str, str]:
    from src.config import settings

    cle = settings.opencode_api_key.strip()
    manquants = [
        nom
        for nom in (ENV_UI_USER, ENV_UI_PASSWORD)
        if not os.environ.get(nom, "").strip()
    ]
    if not cle:
        manquants.append(SECRET_OPENCODE_API_KEY)
    if manquants:
        raise RuntimeError("Secrets manquants pour --push-secrets : " + ", ".join(manquants))
    return {
        SECRET_OPENCODE_API_KEY: cle,
        ENV_UI_USER: os.environ[ENV_UI_USER].strip(),
        ENV_UI_PASSWORD: os.environ[ENV_UI_PASSWORD].strip(),
    }


def deployer(staging: Path, repo_id: str, secrets: dict[str, str]) -> int:
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        print("❌ HF_TOKEN absente de l'environnement.", file=sys.stderr)
        return 1
    try:
        from huggingface_hub import HfApi
    except ImportError:
        print(
            "❌ huggingface_hub absent. Relancer avec : "
            "uv run --with huggingface_hub python scripts/deploy_space.py --deploy",
            file=sys.stderr,
        )
        return 1
    valeurs = [token, *secrets.values()]
    try:
        api = HfApi(token=token)
        api.create_repo(
            repo_id=repo_id, repo_type="space", space_sdk="gradio", exist_ok=True
        )
        for nom, valeur in secrets.items():
            api.add_space_secret(repo_id=repo_id, key=nom, value=valeur)
            print(f"Secret poussé : {nom}")
        api.upload_folder(
            folder_path=str(staging),
            repo_id=repo_id,
            repo_type="space",
            commit_message="Déploie JobPilot",
        )
    except Exception as exc:  # noqa: BLE001 - message assaini
        message = _masquer(f"{type(exc).__name__}: {exc}", valeurs)
        print(f"❌ Déploiement échoué : {message}", file=sys.stderr)
        return 1
    print(f"✅ Space déployé : https://huggingface.co/spaces/{repo_id}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Construit le staging et déploie JobPilot sur un Space Hugging Face."
    )
    parser.add_argument("--staging", type=Path, default=STAGING_DEFAUT)
    parser.add_argument("--deploy", action="store_true")
    parser.add_argument("--repo-id", default=REPO_ID_DEFAUT)
    parser.add_argument("--push-secrets", action="store_true")
    parser.add_argument("--token", help=argparse.SUPPRESS, nargs="?", const="")
    args = parser.parse_args(argv)

    if args.token is not None:
        print(
            "❌ --token est interdit : utilisez la variable d'environnement HF_TOKEN",
            file=sys.stderr,
        )
        return 1

    secrets: dict[str, str] | None = None
    if args.deploy or args.push_secrets:
        try:
            secrets = _secrets()
        except RuntimeError as exc:
            print(f"❌ {exc}", file=sys.stderr)
            return 1

    try:
        staging = construire_staging(args.staging)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"❌ Staging impossible : {exc}", file=sys.stderr)
        return 1
    print(_resume(staging))
    if not (args.deploy or args.push_secrets):
        return 0
    assert secrets is not None
    return deployer(staging, args.repo_id, secrets)


if __name__ == "__main__":
    raise SystemExit(main())
