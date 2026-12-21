"""Résultats Google via SerpApi (clé requise : SERPAPI_API_KEY).

L'API officielle de Google (Custom Search JSON API) n'accepte plus de nouveaux clients
et s'arrête le 1er janvier 2027 : on passe donc par SerpApi, qui renvoie les résultats
Google en JSON.
"""
import httpx

from .. import config
from ..models import Dataset
from .web_common import no_files as list_files  # noqa: F401  (interface commune)
from .web_common import no_headers as download_headers  # noqa: F401
from .web_common import to_dataset, web_query

LABEL = "Google"
KIND = "web"
HINT = "Ajoutez SERPAPI_API_KEY dans le fichier .env pour l'activer."
API = "https://serpapi.com/search.json"


def available() -> bool:
    return bool(config.SERPAPI_API_KEY)


async def search(client: httpx.AsyncClient, query: str, data_type: str, limit: int = 20) -> list[Dataset]:
    r = await client.get(
        API,
        params={
            "engine": "google",
            "q": web_query(query, data_type),
            "num": min(limit, 20),
            "api_key": config.SERPAPI_API_KEY or "",
        },
    )
    r.raise_for_status()
    data = r.json()
    if data.get("error") and not data.get("organic_results"):
        if "hasn't returned any results" in data["error"]:
            return []
        raise RuntimeError(data["error"])
    return [
        to_dataset("google", it.get("title", ""), it["link"], it.get("snippet"), it.get("date"))
        for it in data.get("organic_results") or []
        if it.get("link")
    ]
