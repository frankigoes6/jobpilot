from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Configuration chargée depuis .env (ou variables d'environnement)."""

    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    opencode_api_key: str = ""
    opencode_base_url: str = "https://opencode.ai/inference/go/openai/v1"
    opencode_usage_url: str = "https://opencode.ai/inference/go/v1/usage"
    opencode_model: str = "deepseek-v4.1-flash"
    opencode_embed_model: str = "qwen3-embedding-8b"

    jooble_api_key: str = ""
    jooble_base_url: str = "https://fr.jooble.org/api"

    # Auth de l'interface web (optionnelle : ouverte si les deux sont vides).
    jobpilot_ui_user: str = ""
    jobpilot_ui_password: str = ""
    jobpilot_session_secret: str = ""
    jobpilot_cookie_secure: str = ""

    # Surcharge optionnelle : utile si le projet est dans un dossier synchronisé
    # (iCloud évince les gros fichiers .npy). Vide = data/index du projet.
    jobpilot_index_dir: str = ""

    # Persistance des conversations : Turso si URL + token, sinon SQLite local.
    turso_database_url: str = ""
    turso_auth_token: str = ""
    jobpilot_db_path: str = ""
    la_bonne_alternance_api_key: str = ""
    jobpilot_live_jobs: str = "1"

    llm_top_k: int = 15
    llm_temperature: float = 0.0
    opencode_reasoning_effort: str = "low"
    max_tokens_answer: int = 1200
    max_tokens_letter: int = 5000
    max_tokens_critic: int = 4000

    @property
    def has_llm(self) -> bool:
        return bool(self.opencode_api_key)

    @property
    def has_jooble(self) -> bool:
        return bool(self.jooble_api_key)

    @property
    def chemin_index(self) -> Path:
        """Dossier de l'index dense, surchargeable pour éviter iCloud."""
        if self.jobpilot_index_dir:
            return Path(self.jobpilot_index_dir).expanduser()
        return ROOT / "data" / "index"


settings = Settings()
