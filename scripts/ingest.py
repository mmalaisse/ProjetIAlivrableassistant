"""Bulk-import past validated deliverables into the knowledge base.

Usage:
    python -m scripts.ingest chemin/vers/dossier [--type "Étude de marché"] [--year 2024]
    python -m scripts.ingest samples/references          # demo references

Uses the same configuration as the app (environment variables, or
.streamlit/secrets.toml): QDRANT_URL / QDRANT_API_KEY for Qdrant Cloud, otherwise the
local database in data/qdrant.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from ijc_quality.parsers import SUPPORTED_EXTENSIONS, parse_document
from ijc_quality.rag import KnowledgeBase
from ijc_quality.settings import ROOT, Settings


def load_settings() -> Settings:
    secrets_file = ROOT / ".streamlit" / "secrets.toml"
    secrets = tomllib.loads(secrets_file.read_text()) if secrets_file.exists() else None
    return Settings.load(secrets)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--type", default="", help="Type de livrable (ex. Étude de marché)")
    ap.add_argument("--mission", default="")
    ap.add_argument("--year", default="")
    args = ap.parse_args(argv)

    files = [p for p in sorted(args.folder.rglob("*")) if p.suffix.lower() in SUPPORTED_EXTENSIONS]
    if not files:
        print(f"Aucun fichier .docx/.pptx/.pdf dans {args.folder}")
        return 1
    kb = KnowledgeBase(load_settings())
    for path in files:
        try:
            data = path.read_bytes()
            doc = parse_document(path.name, data)
            n = kb.add_document(doc, data, doc_type=args.type, mission=args.mission,
                                year=args.year)
            print(f"✔ {path.name} : {n} passages indexés")
        except Exception as exc:
            print(f"✘ {path.name} : {exc}", file=sys.stderr)
    print(f"{len(kb.list_documents())} livrable(s) dans la base.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
