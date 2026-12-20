"""RafBul yolları ve ortam değişkenleri."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

ROOT = Path(__file__).resolve().parent

if load_dotenv is not None:
    load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
STORE_PATH = DATA_DIR / "magaza.json"
CATALOG_PATH = DATA_DIR / "urunler.json"
LIST_PATH = DATA_DIR / "liste.json"
VECTOR_DIR = ROOT / "vector_db"


def env(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip()


OLLAMA_HOST = env("OLLAMA_HOST", "http://127.0.0.1:11434")
AGENT_MODEL = env("RAFBUL_AGENT_MODEL", "qwen3:4b")
RAG_MODEL = env("RAFBUL_RAG_MODEL", "gemma3:4b")
EMBEDDING_MODEL = env("RAFBUL_EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-0.6B")
RERANKER_MODEL = env("RAFBUL_RERANKER_MODEL", "Qwen/Qwen3-Reranker-0.6B")
