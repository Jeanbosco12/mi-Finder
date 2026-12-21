"""Recherche web avec l'API Brave Search (clé requise : BRAVE_API_KEY)."""
import httpx

from .. import config
from ..models import Dataset
from .web_common import no_files as list_files  # noqa: F401  (interface commune)
from .web_common import no_headers as download_headers  # noqa: F401
from .web_common import to_dataset, web_query

LABEL = "Brave Search"
KIND = "web"
HINT = "Ajoutez BRAVE_API_KEY dans le fichier .env pour l'activer."
API = "https://api.search.brave.com/res/v1/web/search"


def available() -> bool:
    return bool(config.BRAVE_API_KEY)


async def search(client: httpx.AsyncClient, query: str, data_type: str, limit: int = 20) -> list[Dataset]:
    r = await client.get(
        API,
        params={"q": web_query(query, data_type), "count": min(limit, 20)},
        headers={"X-Subscription-Token": config.BRAVE_API_KEY or "", "Accept": "application/json"},
    )
    r.raise_for_status()
    results = ((r.json().get("web") or {}).get("results")) or []
    return [
        to_dataset("brave", it.get("title", ""), it["url"], it.get("description"), it.get("page_age") or it.get("age"))
        for it in results
        if it.get("url")
    ]
