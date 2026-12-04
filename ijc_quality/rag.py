"""Knowledge base of past, validated IJC deliverables (RAG).

Past deliverables are split into passages, embedded with a multilingual model
(FastEmbed, runs on CPU, no API key) and stored in Qdrant:
- Qdrant Cloud when QDRANT_URL is set (persistent: recommended on Streamlit Cloud);
- otherwise a local on-disk database in data/qdrant (development).

When a new deliverable is reviewed, the most similar past deliverables and passages
are retrieved and given to Claude as *references* ("how a validated IJC deliverable
looks"). Nothing is trained: the model reads the references at review time.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from qdrant_client import QdrantClient, models

from .models import ParsedDocument
from .settings import Settings

log = logging.getLogger(__name__)

CHUNK_CHARS = 1500
MAX_QUERY_SECTIONS = 12


class Embedder(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FastEmbedEmbedder:
    def __init__(self, model_name: str):
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name)
        self.dim = len(next(iter(self._model.embed(["dimension probe"]))))

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.embed(texts)]


@dataclass
class Reference:
    filename: str
    doc_type: str
    title: str
    location: str
    text: str
    score: float


def document_id(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:32]


def _chunks(doc: ParsedDocument) -> list[tuple[str, str]]:
    """(location, text) passages of roughly CHUNK_CHARS characters."""
    out: list[tuple[str, str]] = []
    buf, locs = "", []
    for s in doc.sections:
        text = s.text.strip()
        if not text:
            continue
        if buf and len(buf) + len(text) > CHUNK_CHARS:
            out.append((_loc_range(locs), buf))
            buf, locs = "", []
        while len(text) > CHUNK_CHARS * 2:  # very long section
            out.append((s.location, text[:CHUNK_CHARS]))
            text = text[CHUNK_CHARS:]
        buf += ("\n\n" if buf else "") + text
        locs.append(s.location)
    if buf:
        out.append((_loc_range(locs), buf))
    return out


def _loc_range(locs: list[str]) -> str:
    return locs[0] if len(locs) == 1 else f"{locs[0]} → {locs[-1]}"


class KnowledgeBase:
    def __init__(self, settings: Settings, embedder: Embedder | None = None,
                 client: QdrantClient | None = None):
        self.settings = settings
        self.collection = settings.qdrant_collection
        self.embedder = embedder or FastEmbedEmbedder(settings.embedding_model)
        if client is not None:
            self.client = client
        elif settings.qdrant_url:
            self.client = QdrantClient(url=settings.qdrant_url,
                                       api_key=settings.qdrant_api_key or None, timeout=60)
        else:
            self.client = QdrantClient(path=settings.qdrant_path)
        self._ensure_collection()

    @property
    def is_remote(self) -> bool:
        return bool(self.settings.qdrant_url)

    def _ensure_collection(self) -> None:
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection,
                vectors_config=models.VectorParams(size=self.embedder.dim,
                                                   distance=models.Distance.COSINE),
            )
        if not self.is_remote:  # payload indexes only matter on a Qdrant server
            return
        for field in ("doc_id", "kind"):
            try:
                self.client.create_payload_index(self.collection, field,
                                                 models.PayloadSchemaType.KEYWORD)
            except Exception:  # already exists / unsupported in local mode
                pass

    # ------------------------------------------------------------------ write
    def add_document(self, doc: ParsedDocument, data: bytes, doc_type: str = "",
                     mission: str = "", year: str = "", notes: str = "") -> int:
        """Index a validated deliverable. Returns the number of passages stored."""
        doc_id = document_id(data)
        self.delete_document(doc_id)  # re-import replaces the previous version
        base = {
            "doc_id": doc_id,
            "filename": doc.filename,
            "file_type": doc.file_type,
            "language": doc.language,
            "doc_type": doc_type,
            "mission": mission,
            "year": year,
            "notes": notes,
            "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        outline = "\n".join(doc.outline())
        profile = f"{doc_type}\n{mission}\n{outline}\n\n{doc.full_text[:2000]}"
        chunks = _chunks(doc)
        vectors = self.embedder.embed([profile] + [t for _, t in chunks])
        points = [models.PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc_id}/outline")),
            vector=vectors[0],
            payload={**base, "kind": "outline", "location": "Plan du document",
                     "text": outline or doc.full_text[:1500],
                     "section_count": len(doc.sections)},
        )]
        for i, ((loc, text), vec) in enumerate(zip(chunks, vectors[1:])):
            points.append(models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc_id}/{i}")),
                vector=vec,
                payload={**base, "kind": "chunk", "location": loc, "text": text},
            ))
        self.client.upsert(self.collection, points=points, wait=True)
        return len(chunks)

    def delete_document(self, doc_id: str) -> None:
        self.client.delete(
            self.collection,
            points_selector=models.FilterSelector(filter=models.Filter(must=[
                models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id))
            ])),
            wait=True,
        )

    # ------------------------------------------------------------------- read
    def list_documents(self) -> list[dict]:
        docs, offset = [], None
        flt = models.Filter(must=[models.FieldCondition(
            key="kind", match=models.MatchValue(value="outline"))])
        while True:
            points, offset = self.client.scroll(self.collection, scroll_filter=flt,
                                                limit=100, offset=offset, with_vectors=False)
            docs.extend(p.payload for p in points)
            if offset is None:
                break
        return sorted(docs, key=lambda d: d.get("added_at", ""), reverse=True)

    def _query(self, vector: list[float], kind: str, limit: int):
        return self.client.query_points(
            self.collection, query=vector, limit=limit, with_payload=True,
            query_filter=models.Filter(must=[models.FieldCondition(
                key="kind", match=models.MatchValue(value=kind))]),
        ).points

    def find_references(self, doc: ParsedDocument, top_k: int | None = None) -> list[Reference]:
        """Similar past deliverables (their outline) + the most relevant passages."""
        top_k = top_k or self.settings.rag_top_k
        outline = "\n".join(doc.outline())
        profile = f"{outline}\n\n{doc.full_text[:2000]}"

        sections = [s for s in doc.sections if len(s.text.strip()) > 80]
        if len(sections) > MAX_QUERY_SECTIONS:  # spread queries over the whole document
            step = len(sections) / MAX_QUERY_SECTIONS
            sections = [sections[int(i * step)] for i in range(MAX_QUERY_SECTIONS)]
        vectors = self.embedder.embed([profile] + [s.text[:CHUNK_CHARS] for s in sections])

        refs: dict[str, Reference] = {}

        def keep(point):
            p = point.payload
            key = f"{p['doc_id']}/{p['location']}/{p['kind']}"
            if key not in refs or refs[key].score < point.score:
                refs[key] = Reference(
                    filename=p.get("filename", ""), doc_type=p.get("doc_type", ""),
                    title="Plan" if p["kind"] == "outline" else "Extrait",
                    location=p.get("location", ""), text=p.get("text", ""),
                    score=float(point.score),
                )

        for point in self._query(vectors[0], "outline", 3):
            keep(point)
        for vec in vectors[1:]:
            for point in self._query(vec, "chunk", 2):
                keep(point)

        outlines = sorted((r for r in refs.values() if r.title == "Plan"),
                          key=lambda r: -r.score)
        passages = sorted((r for r in refs.values() if r.title != "Plan"),
                          key=lambda r: -r.score)
        return outlines + passages[:top_k]
