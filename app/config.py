"""All settings come from environment variables (or a .env file)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


# Which provider answers questions: "ollama" (local, free), "gemini" or "groq" (free API tiers)
CHAT_PROVIDER = _get("CHAT_PROVIDER", "ollama").lower()
# Which provider turns text into vectors: "ollama" or "gemini" (Groq has no embeddings)
EMBED_PROVIDER = _get("EMBED_PROVIDER", "ollama").lower()

# Ollama (runs on your machine)
OLLAMA_URL = _get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_CHAT_MODEL = _get("OLLAMA_CHAT_MODEL", "llama3.2:3b")
OLLAMA_EMBED_MODEL = _get("OLLAMA_EMBED_MODEL", "nomic-embed-text")

# Google Gemini API
GEMINI_API_KEY = _get("GEMINI_API_KEY")
GEMINI_CHAT_MODEL = _get("GEMINI_CHAT_MODEL", "gemini-2.5-flash")
GEMINI_EMBED_MODEL = _get("GEMINI_EMBED_MODEL", "gemini-embedding-001")

# Groq API (OpenAI-compatible)
GROQ_API_KEY = _get("GROQ_API_KEY")
GROQ_CHAT_MODEL = _get("GROQ_CHAT_MODEL", "llama-3.3-70b-versatile")

# Retrieval & limits
TOP_K = int(_get("TOP_K", "5"))
CHUNK_WORDS = int(_get("CHUNK_WORDS", "180"))
CHUNK_OVERLAP = int(_get("CHUNK_OVERLAP", "40"))
MAX_UPLOAD_MB = int(_get("MAX_UPLOAD_MB", "30"))
# How much course text one model call may see (small local models have small context windows)
BLOCK_CHARS = int(_get("BLOCK_CHARS", "6000"))
REQUEST_TIMEOUT = float(_get("REQUEST_TIMEOUT", "180"))

DATA_DIR = Path(_get("DATA_DIR", str(ROOT / "data")))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "qraya.db"


def chat_model() -> str:
    return {"ollama": OLLAMA_CHAT_MODEL, "gemini": GEMINI_CHAT_MODEL, "groq": GROQ_CHAT_MODEL}.get(CHAT_PROVIDER, "?")


def embed_model() -> str:
    """Name stored with each course, so a switch of embedding model is detected."""
    name = {"ollama": OLLAMA_EMBED_MODEL, "gemini": GEMINI_EMBED_MODEL}.get(EMBED_PROVIDER, "?")
    return f"{EMBED_PROVIDER}:{name}"
