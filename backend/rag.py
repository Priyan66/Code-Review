"""ChromaDB-backed codebase RAG."""
from __future__ import annotations

import logging
import os
import re
from typing import Any

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

logger = logging.getLogger("codereview.rag")

CHROMA_PATH = os.getenv("CHROMA_PERSIST_PATH", "./chroma_db")
_MODEL_NAME = "all-MiniLM-L6-v2"


def _sanitize(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_")
    return s[:60] or "default"


class CodebaseRAG:
    def __init__(self, persist_path: str = CHROMA_PATH) -> None:
        os.makedirs(persist_path, exist_ok=True)
        self.client = chromadb.PersistentClient(
            path=persist_path,
            settings=Settings(anonymized_telemetry=False, allow_reset=False),
        )
        logger.info("Loading embedding model %s …", _MODEL_NAME)
        self._embedder = SentenceTransformer(_MODEL_NAME)
        self._indexed_repos: set[str] = set()

    # ------------------------------------------------------------------
    def _collection(self, repo_name: str):
        return self.client.get_or_create_collection(
            name=_sanitize(repo_name),
            metadata={"repo": repo_name},
        )

    def _embed(self, texts: list[str]) -> list[list[float]]:
        embs = self._embedder.encode(texts, convert_to_numpy=True, show_progress_bar=False)
        return embs.tolist()

    @staticmethod
    def _chunk(content: str, size: int = 100, overlap: int = 20) -> list[tuple[int, str]]:
        lines = content.splitlines()
        if not lines:
            return []
        chunks: list[tuple[int, str]] = []
        step = max(1, size - overlap)
        i = 0
        idx = 0
        while i < len(lines):
            block = "\n".join(lines[i : i + size])
            chunks.append((idx, block))
            idx += 1
            if i + size >= len(lines):
                break
            i += step
        return chunks

    # ------------------------------------------------------------------
    def has_repo_indexed(self, repo_name: str) -> bool:
        if repo_name in self._indexed_repos:
            return True
        try:
            col = self._collection(repo_name)
            return col.count() > 0
        except Exception:  # noqa: BLE001
            return False

    def index_repo(self, repo_name: str, files: list[dict[str, Any]]) -> None:
        """Index a set of files: each dict must have `filename` and `content`."""
        col = self._collection(repo_name)
        docs: list[str] = []
        metas: list[dict[str, Any]] = []
        ids: list[str] = []
        for f in files:
            content = f.get("content") or ""
            filename = f["filename"]
            if not content.strip():
                continue
            for idx, chunk in self._chunk(content):
                docs.append(chunk)
                metas.append({"filename": filename, "repo": repo_name, "chunk_index": idx})
                ids.append(f"{_sanitize(filename)}::{idx}")
        if not docs:
            return
        embeddings = self._embed(docs)
        # Upsert to overwrite previous chunks for these ids
        try:
            col.upsert(ids=ids, documents=docs, metadatas=metas, embeddings=embeddings)
        except Exception:  # noqa: BLE001
            # fall back to add (older chroma versions)
            col.add(ids=ids, documents=docs, metadatas=metas, embeddings=embeddings)
        self._indexed_repos.add(repo_name)
        logger.info("Indexed %d chunks for %s", len(docs), repo_name)

    def get_relevant_context(self, repo_name: str, query: str, n_results: int = 5) -> str:
        try:
            col = self._collection(repo_name)
            if col.count() == 0:
                return ""
            emb = self._embed([query])[0]
            res = col.query(query_embeddings=[emb], n_results=n_results)
            docs = res.get("documents", [[]])[0]
            metas = res.get("metadatas", [[]])[0]
            parts: list[str] = []
            for d, m in zip(docs, metas):
                parts.append(f"// --- {m.get('filename', '?')} (chunk {m.get('chunk_index', '?')}) ---\n{d}")
            return "\n\n".join(parts)
        except Exception as exc:  # noqa: BLE001
            logger.warning("RAG query failed: %s", exc)
            return ""
