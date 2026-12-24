"""Settings from the environment (prefix ``OPENPAPERS_``) and secrets from files.

A secret ``name`` is the file ``/run/secrets/<name>`` (where compose mounts it); an environment
variable of the same setting wins. An empty variable means empty, not "use the default": that is how
an optional service is switched off.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import (
    BaseSettings,
    NestedSecretsSettingsSource,
    NoDecode,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

SECRETS_DIR = "/run/secrets"


class Settings(BaseSettings):
    """Every setting of the API and the worker."""

    model_config = SettingsConfigDict(
        env_prefix="OPENPAPERS_",
        secrets_dir=SECRETS_DIR,
        # Secret files carry the bare name (`db_password`), not the variable's prefix.
        secrets_prefix="",
        secrets_dir_missing="ok",
    )

    # Files and addresses
    store_dir: Path
    libraries_config: Path = Path("config/libraries.yaml")
    mail_config: Path = Path("config/mail.yaml")
    bind: str = "127.0.0.1"
    hearth_network: str = "run_openwebui_oi_net"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Database and queue
    db_host: str = "openpapers-postgres"
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str = "openpapers"
    db_user: str = "openpapers"
    db_password: SecretStr | None = None
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_pool_timeout_s: float = Field(default=2.0, gt=0)
    db_statement_timeout_ms: int = Field(default=2000, ge=1)
    redis_url: str = "redis://openpapers-redis:6379/0"

    # Sign-in and links
    auth: Literal["local", "gate"] = "local"
    gate_secret_file: Path = Path(SECRETS_DIR) / "gate_secret"
    signout_url: str = ""
    session_max_age_s: int = Field(default=2_592_000, ge=60)
    session_secret: SecretStr | None = None
    cursor_secret: SecretStr | None = None
    link_secret: SecretStr | None = None
    link_max_days: int = Field(default=90, ge=1, le=90)

    # Processing
    max_upload_mb: int = Field(default=512, ge=1)
    max_pages: int = Field(default=3000, ge=1)
    # Celery's --concurrency: documents the worker processes at once.
    worker_cpus: int = Field(default=6, ge=1, le=64)
    engine_timeout_s: int = Field(default=300, ge=1)
    engine_memory_mb: int = Field(default=2048, ge=128)
    gotenberg_url: str = "http://gotenberg:3000"
    gotenberg_password: SecretStr | None = None
    docling_url: str = "http://docling:5001"
    docling_timeout_s: int = Field(default=900, ge=1)
    tika_url: str = "http://tika:9998"
    ocr_engine: Literal["tesseract", "openprocessor"] = "tesseract"
    openprocessor_url: str = "http://openprocessor-api:8000"
    op_inference_key: SecretStr | None = None
    # The cards OpenProcessor runs OCR on, as ``gpu_lease.py status`` numbers them (a comma list).
    # Not card 0 by default: Docling and Glimmer hold it.
    openprocessor_gpus: Annotated[list[int], NoDecode] = Field(default=[1, 2], min_length=1)
    ocr_max_wait_h: float = Field(default=12.0, ge=0)
    gpu_lease_status_cmd: str = ""
    # How a date like 03/04/2025 in a document is read.
    date_order: Literal["MDY", "DMY"] = "MDY"
    scan_interval_s: int = Field(default=900, ge=60)
    backfill_docs_per_hour: int = Field(default=600, ge=1)

    # Embeddings, search and Ask
    embed_backend: Literal["fastembed", "http"] = "fastembed"
    rerank_backend: Literal["off", "fastembed", "http"] = "off"
    # A local OpenAI-compatible model server; empty: off.
    local_llm_url: str = ""
    local_llm_model: str = ""
    facts_llm: bool = False
    embed_model: str = "BAAI/bge-small-en-v1.5"
    embed_revision: str = ""
    models_dir: Path = Path("/mnt/nas/ai/models/opensuite")
    search_candidates: int = Field(default=200, ge=1, le=1000)
    rrf_k: int = Field(default=60, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    llm_model: str = "claude-haiku-5-5"
    llm_timeout_s: float = Field(default=120.0, gt=0)
    llm_first_token_timeout_s: float = Field(default=30.0, gt=0)
    anthropic_api_key: SecretStr | None = None
    ask_max_chunks: int = Field(default=10, ge=1, le=50)
    ask_concurrency: int = Field(default=2, ge=1, le=16)

    @field_validator("openprocessor_gpus", mode="before")
    @classmethod
    def _comma_list(cls, value: object) -> object:
        """``1,2`` in the environment (NoDecode keeps it from being read as JSON)."""
        if isinstance(value, str):
            return [int(part) for part in value.split(",") if part.strip()]
        return value

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Arguments, then the environment, then the secret files. No ``.env`` is read here."""
        return init_settings, env_settings, NestedSecretsSettingsSource(file_secret_settings)
