"""Central configuration. All LLM settings come from the environment."""
import os
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = {".docx", ".pdf", ".txt"}
LANGUAGES = {"auto", "en", "hi", "bn", "as", "te"}
# Display names for the supported languages (code -> label).
LANGUAGE_NAMES = {
    "auto": "Auto-detect",
    "en": "English",
    "hi": "Hindi (हिन्दी)",
    "bn": "Bengali (বাংলা)",
    "as": "Assamese (অসমীয়া)",
    "te": "Telugu (తెలుగు)",
}
MAX_COMPARISON_FILES = 5  # comparison mode accepts 2-5 files


_PLACEHOLDERS = {"", "your_groq_api_key_here", "your-api-key",
                 "placeholder", "changeme", "none", "null"}


def _clean_key(value) -> str:
    key = (value or "").strip().strip("\"'").strip()
    if key.lower() in _PLACEHOLDERS or (key.startswith("<") and key.endswith(">")):
        return ""
    return key


def env_file_found() -> bool:
    return (BACKEND_DIR / ".env").is_file()


def groq_api_key() -> str:
    # Re-read backend/.env on every call so pasting the key while the
    # backend is already running is picked up without a restart.
    # (load_dotenv at import time alone required a restart.)
    try:
        values = dotenv_values(BACKEND_DIR / ".env")
    except Exception:
        values = {}
    return _clean_key(values.get("GROQ_API_KEY")) or _clean_key(
        os.getenv("GROQ_API_KEY"))


def groq_model() -> str:
    return (os.getenv("GROQ_MODEL") or "llama-3.3-70b-versatile").strip()


def groq_temperature() -> float:
    try:
        return float(os.getenv("GROQ_TEMPERATURE", "0"))
    except ValueError:
        return 0.0


def groq_max_tokens() -> int:
    try:
        return int(os.getenv("GROQ_MAX_TOKENS", "4096"))
    except ValueError:
        return 4096


def db_path() -> Path:
    override = os.getenv("BHASHAGUARD_DB_PATH")
    if override:
        return Path(override)
    return BACKEND_DIR / "data" / "bhashaguard.db"


def upload_dir() -> Path:
    override = os.getenv("BHASHAGUARD_UPLOAD_DIR")
    if override:
        return Path(override)
    return BACKEND_DIR / "data" / "uploads"


def sample_dir() -> Path:
    override = os.getenv("BHASHAGUARD_SAMPLE_DIR")
    if override:
        return Path(override)
    return BACKEND_DIR.parent / "sample_documents"


def benchmark_results_path() -> Path:
    override = os.getenv("BHASHAGUARD_BENCHMARK_RESULTS")
    if override:
        return Path(override)
    return BACKEND_DIR.parent / "benchmarks" / "results.json"
