"""Configuration lue depuis les variables d'environnement (ou un fichier .env)."""
import os
from pathlib import Path

# Charge un fichier .env à la racine du projet s'il existe (sans dépendance externe)
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
if _ENV_FILE.exists():
    for _line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _key, _value = _line.split("=", 1)
            os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))

# --- Catalogues de datasets (jetons optionnels) ---
HF_TOKEN = os.getenv("HF_TOKEN") or None
ZENODO_TOKEN = os.getenv("ZENODO_TOKEN") or None

# --- Moteurs de recherche web (désactivés sans clé) ---
BRAVE_API_KEY = os.getenv("BRAVE_API_KEY") or None      # https://api-dashboard.search.brave.com
SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY") or None  # résultats Google via https://serpapi.com

# --- Reformulation des requêtes par IA (optionnelle) ---
# LLM_PROVIDER : "anthropic", "openai" (toute API compatible OpenAI : OpenAI, Groq, Ollama…) ou "none".
# Par défaut : anthropic si ANTHROPIC_API_KEY existe, sinon openai si OPENAI_API_KEY ou LLM_BASE_URL existe.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY") or None
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or None
LLM_BASE_URL = os.getenv("LLM_BASE_URL") or None  # ex. http://localhost:11434/v1 pour Ollama
LLM_PROVIDER = (os.getenv("LLM_PROVIDER") or "").lower() or (
    "anthropic" if ANTHROPIC_API_KEY else "openai" if (OPENAI_API_KEY or LLM_BASE_URL) else "none"
)
LLM_MODEL = os.getenv("LLM_MODEL") or ("claude-haiku-5-5" if LLM_PROVIDER == "anthropic" else "gpt-4o-mini")

# --- Limites ---
MAX_ZIP_MB = int(os.getenv("MAX_ZIP_MB", "500"))
MAX_ZIP_BYTES = MAX_ZIP_MB * 1024 * 1024
MAX_FILES = int(os.getenv("MAX_FILES", "5000"))
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "30"))
