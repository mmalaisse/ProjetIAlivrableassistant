"""Configuration: environment variables / Streamlit secrets + YAML files."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


def _get(secrets: Mapping[str, Any] | None, key: str, default: str = "") -> str:
    if secrets is not None:
        try:
            if key in secrets:
                return str(secrets[key])
        except Exception:  # st.secrets raises if no secrets file exists
            pass
    return os.environ.get(key, default)


@dataclass
class Settings:
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-5"
    claude_effort: str = "high"

    languagetool_url: str = "https://api.languagetool.org/v2/check"
    languagetool_username: str = ""
    languagetool_api_key: str = ""

    qdrant_url: str = ""  # empty -> local on-disk storage (qdrant_path)
    qdrant_api_key: str = ""
    qdrant_path: str = str(ROOT / "data" / "qdrant")
    qdrant_collection: str = "ijc_livrables"
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    rag_top_k: int = 8

    app_password: str = ""
    admin_password: str = ""

    max_document_chars: int = 400_000

    extra: dict = field(default_factory=dict)

    @property
    def claude_enabled(self) -> bool:
        return bool(self.anthropic_api_key)

    @classmethod
    def load(cls, secrets: Mapping[str, Any] | None = None) -> "Settings":
        s = cls()
        s.anthropic_api_key = _get(secrets, "ANTHROPIC_API_KEY")
        s.claude_model = _get(secrets, "CLAUDE_MODEL", s.claude_model)
        s.claude_effort = _get(secrets, "CLAUDE_EFFORT", s.claude_effort)
        s.languagetool_url = _get(secrets, "LANGUAGETOOL_URL", s.languagetool_url)
        s.languagetool_username = _get(secrets, "LANGUAGETOOL_USERNAME")
        s.languagetool_api_key = _get(secrets, "LANGUAGETOOL_API_KEY")
        s.qdrant_url = _get(secrets, "QDRANT_URL")
        s.qdrant_api_key = _get(secrets, "QDRANT_API_KEY")
        s.qdrant_path = _get(secrets, "QDRANT_PATH", s.qdrant_path)
        s.qdrant_collection = _get(secrets, "QDRANT_COLLECTION", s.qdrant_collection)
        s.embedding_model = _get(secrets, "EMBEDDING_MODEL", s.embedding_model)
        s.rag_top_k = int(_get(secrets, "RAG_TOP_K", str(s.rag_top_k)))
        s.app_password = _get(secrets, "APP_PASSWORD")
        s.admin_password = _get(secrets, "ADMIN_PASSWORD")
        s.max_document_chars = int(
            _get(secrets, "MAX_DOCUMENT_CHARS", str(s.max_document_chars))
        )
        return s


def _load_yaml(name: str) -> dict:
    with open(CONFIG_DIR / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@lru_cache(maxsize=1)
def quality_grid() -> dict:
    return _load_yaml("quality_grid.yaml")


@lru_cache(maxsize=1)
def charte() -> dict:
    return _load_yaml("charte_ijc.yaml")


@lru_cache(maxsize=1)
def livrable_type() -> str:
    path = CONFIG_DIR / "livrable_type_ijc.md"
    return path.read_text(encoding="utf-8") if path.exists() else ""


@lru_cache(maxsize=1)
def custom_dictionary() -> frozenset[str]:
    path = CONFIG_DIR / "dictionnaire.txt"
    if not path.exists():
        return frozenset()
    words = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            words.add(line.lower())
    return frozenset(words)
