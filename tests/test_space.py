from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.deploy_space import (
    ENV_UI_PASSWORD,
    ENV_UI_USER,
    SECRET_OPENCODE_API_KEY,
    construire_staging,
    main,
)

RACINE = Path(__file__).resolve().parents[1]


def test_construire_staging_contient_le_necessaire(tmp_path: Path) -> None:
    staging = construire_staging(tmp_path / "space")
    attendus = [
        "app.py",
        "src/agent/tools.py",
        "configs/pipeline.yaml",
        "data/corpus/passages.jsonl",
        "data/index/embeddings_meta.json",
        "data/cv/cv.md",
        "data/suivi/suivi_demo.xlsx",
        "data/snapshot/offers_2026-12-03.json",
        "requirements.txt",
        "README.md",
    ]
    for relatif in attendus:
        assert (staging / relatif).is_file(), relatif
    meta_path = RACINE / "data" / "index" / "embeddings_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert (staging / "data" / "index" / meta["fichier"]).is_file()
    assert list((staging / "data" / "index").glob("*.npy"))


def test_construire_staging_exclut_les_fichiers_interdits(tmp_path: Path) -> None:
    staging = construire_staging(tmp_path / "space")
    noms_racine = {p.name for p in staging.iterdir()}
    for interdit in (
        ".env",
        "out",
        "cache",
        "logs",
        "results",
        "eval",
        "tests",
        "docs",
    ):
        assert interdit not in noms_racine, interdit
    assert not any(p.name == ".env" for p in staging.rglob("*"))
    assert not any(p.name == "__pycache__" for p in staging.rglob("*"))
    assert not any(p.suffix in {".pyc", ".tmp"} for p in staging.rglob("*"))
    assert not any(p.suffix in {".rtf", ".pdf", ".docx"} for p in staging.rglob("*"))


def test_construire_staging_taille_raisonnable(tmp_path: Path) -> None:
    staging = construire_staging(tmp_path / "space")
    taille = sum(p.stat().st_size for p in staging.rglob("*") if p.is_file())
    assert 0 < taille < 50 * 1024 * 1024


def test_readme_et_requirements(tmp_path: Path) -> None:
    staging = construire_staging(tmp_path / "space")
    readme = (staging / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("---\n")
    for ligne in (
        "title: JobPilot",
        'emoji: "💼"',
        "colorFrom: blue",
        "colorTo: indigo",
        "sdk: gradio",
        "sdk_version: 6.33.1",
        "app_file: app.py",
        "pinned: false",
        "license: mit",
    ):
        assert ligne in readme, ligne
    frontmatter = readme.split("---")[1]
    description = next(
        ligne.split(":", 1)[1].strip().strip('"')
        for ligne in frontmatter.splitlines()
        if ligne.startswith("short_description:")
    )
    assert 0 < len(description) < 60
    assert "localStorage" in readme
    assert "Accès protégé" in readme
    for marqueur in ("OPENCODE_API_KEY", "JOBPILOT_UI_PASSWORD", "HF_TOKEN", "hf_"):
        assert marqueur not in readme

    requirements = (staging / "requirements.txt").read_text(encoding="utf-8")
    lignes = [ligne.strip() for ligne in requirements.splitlines() if ligne.strip()]
    assert "gradio==6.33.1" in lignes
    assert "pypdf==7.4.0" in lignes
    assert all("pytest" not in ligne and "ruff" not in ligne for ligne in lignes)
    noms = [ligne.split("==")[0].split(">=")[0].strip().lower() for ligne in lignes]
    assert len(noms) == len(set(noms))
    for attendu in (
        "httpx>=0.27",
        "pydantic>=2.7",
        "pydantic-settings>=2.3",
        "python-docx>=1.1",
        "openpyxl>=3.1",
        "pyyaml>=6.0",
        "typer>=0.12",
        "rich>=13.7",
        "numpy>=2.4.6",
    ):
        assert attendu in lignes


def test_construire_staging_ecrase_proprement(tmp_path: Path) -> None:
    destination = tmp_path / "space"
    construire_staging(destination)
    parasite = destination / "parasite.txt"
    parasite.write_text("x", encoding="utf-8")
    (destination / "vieux_dossier").mkdir()
    construire_staging(destination)
    assert not parasite.exists()
    assert not (destination / "vieux_dossier").exists()


def test_noms_env_coherents_avec_app() -> None:
    app_source = (RACINE / "app.py").read_text(encoding="utf-8")
    deploy_source = (RACINE / "scripts" / "deploy_space.py").read_text(encoding="utf-8")
    for nom in (ENV_UI_USER, ENV_UI_PASSWORD):
        assert nom in app_source and nom in deploy_source
    assert SECRET_OPENCODE_API_KEY in app_source
    assert SECRET_OPENCODE_API_KEY in deploy_source


def test_main_sans_deploy(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    destination = tmp_path / "space"
    code = main(["--staging", str(destination)])
    assert code == 0
    sortie = capsys.readouterr().out
    assert "Fichiers :" in sortie
    assert "Racine :" in sortie
    assert (destination / "app.py").is_file()
    assert (destination / "README.md").is_file()


@pytest.mark.parametrize("nom", ["src", "data", "out", "configs"])
def test_staging_refuse_dossier_dangereux(nom: str) -> None:
    cible = RACINE / nom
    assert cible.exists()
    with pytest.raises(SystemExit):
        main(["--staging", str(cible)])
    assert cible.exists()


def test_staging_refuse_depot_lui_meme() -> None:
    with pytest.raises(SystemExit):
        construire_staging(RACINE)


def test_token_refuse_sans_afficher_la_valeur(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    destination = tmp_path / "space"
    code = main(["--staging", str(destination), "--token", "xxx"])
    assert code != 0
    sortie = capsys.readouterr()
    assert "xxx" not in sortie.out and "xxx" not in sortie.err
    assert "--token est interdit" in sortie.err
    assert not destination.exists()


def test_deploy_sans_credentials_echoue_avant_reseau(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(ENV_UI_USER, raising=False)
    monkeypatch.delenv(ENV_UI_PASSWORD, raising=False)
    monkeypatch.setenv("HF_TOKEN", "hf_faux_token")
    appels: list[str] = []

    fake_hf = types.ModuleType("huggingface_hub")

    class HfApi:
        def __init__(self, token: str | None = None) -> None:
            appels.append("init")

    fake_hf.HfApi = HfApi  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "huggingface_hub", fake_hf)

    destination = tmp_path / "space"
    code = main(["--staging", str(destination), "--deploy"])
    assert code != 0
    assert appels == []
    sortie = capsys.readouterr()
    assert ENV_UI_USER in sortie.err
    assert ENV_UI_PASSWORD in sortie.err
    assert not destination.exists()


def test_deploy_ordre_create_repo_secrets_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_config = types.ModuleType("src.config")
    fake_config.settings = SimpleNamespace(opencode_api_key="cle-test-opencode")  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "src.config", fake_config)
    monkeypatch.setenv("HF_TOKEN", "hf_faux_token_deploy")
    monkeypatch.setenv(ENV_UI_USER, "jury-user")
    monkeypatch.setenv(ENV_UI_PASSWORD, "jury-pass-secret")

    appels: list[tuple[str, dict]] = []

    class HfApi:
        def __init__(self, token: str | None = None) -> None:
            appels.append(("init", {"token": token}))

        def create_repo(self, **kwargs) -> None:
            appels.append(("create_repo", kwargs))

        def add_space_secret(self, **kwargs) -> None:
            appels.append(("add_space_secret", kwargs))

        def upload_folder(self, **kwargs) -> None:
            appels.append(("upload_folder", kwargs))

    fake_hf = types.ModuleType("huggingface_hub")
    fake_hf.HfApi = HfApi  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "huggingface_hub", fake_hf)

    destination = tmp_path / "space"
    code = main(["--staging", str(destination), "--deploy"])
    assert code == 0
    noms = [nom for nom, _ in appels]
    assert noms == [
        "init",
        "create_repo",
        "add_space_secret",
        "add_space_secret",
        "add_space_secret",
        "upload_folder",
    ]
    assert appels[1][1]["repo_id"] == "TwoNests/jobpilot"
    assert appels[1][1]["repo_type"] == "space"
    assert appels[1][1]["space_sdk"] == "gradio"
    secrets = {kw["key"]: kw["value"] for _, kw in appels[2:5]}
    assert secrets == {
        SECRET_OPENCODE_API_KEY: "cle-test-opencode",
        ENV_UI_USER: "jury-user",
        ENV_UI_PASSWORD: "jury-pass-secret",
    }
    assert appels[5][1]["folder_path"] == str(destination)
    sortie = capsys.readouterr()
    for secret in ("hf_faux_token_deploy", "cle-test-opencode", "jury-pass-secret"):
        assert secret not in sortie.out and secret not in sortie.err
    for nom in (SECRET_OPENCODE_API_KEY, ENV_UI_USER, ENV_UI_PASSWORD):
        assert nom in sortie.out
    assert "https://huggingface.co/spaces/TwoNests/jobpilot" in sortie.out
