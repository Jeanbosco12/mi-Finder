"""Recherche et listing de fichiers sur Zenodo (API publique)."""
import re
from urllib.parse import quote

import httpx

from ..config import MAX_FILES, ZENODO_TOKEN
from ..models import Dataset, RemoteFile
from ..utils import ext_of, strip_html, types_from_exts

LABEL = "Zenodo"
KIND = "catalogue"
HINT = ""


def available() -> bool:
    return True


API = "https://zenodo.org/api"
SITE = "https://zenodo.org/records"

# Mots ajoutés à la requête pour orienter vers un type de données
TYPE_TERMS = {
    "images": "(image OR images OR photo OR photos)",
    "texte": "(text OR corpus OR texte)",
    "tableau": "(table OR tabular OR csv)",
    "audio": "(audio OR sound OR speech)",
    "video": "(video OR videos)",
}

# Caractères spéciaux de la syntaxe de recherche Elasticsearch
_SPECIAL_RE = re.compile(r'[+\-=&|><!(){}\[\]^"~*?:\\/]')


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {ZENODO_TOKEN}"} if ZENODO_TOKEN else {}


def _file_entries(files) -> list[dict]:
    """Zenodo renvoie parfois une liste, parfois {"entries": {...}}."""
    if isinstance(files, dict):
        entries = files.get("entries") or {}
        return list(entries.values()) if isinstance(entries, dict) else list(entries)
    return list(files or [])


def _file_url(record_id: str, f: dict) -> str:
    link = (f.get("links") or {}).get("self") or (f.get("links") or {}).get("content")
    return link or f"{SITE}/{record_id}/files/{quote(f.get('key', ''))}?download=1"


def _to_dataset(h: dict) -> Dataset:
    md = h.get("metadata") or {}
    rid = str(h.get("id") or h.get("recid", ""))
    files = _file_entries(h.get("files"))
    exts = {ext_of(f.get("key", "")) for f in files} - {""}
    lic = md.get("license")
    if isinstance(lic, dict):
        lic = lic.get("id") or lic.get("title")
    links = h.get("links") or {}
    return Dataset(
        source="zenodo",
        id=rid,
        title=md.get("title") or f"Zenodo {rid}",
        description=strip_html(md.get("description")),
        url=links.get("self_html") or links.get("html") or f"{SITE}/{rid}",
        license=lic,
        modalities=types_from_exts(exts),
        formats=sorted(exts),
        downloads=(h.get("stats") or {}).get("downloads"),
        size_bytes=sum(f.get("size") or 0 for f in files) or None,
        updated=h.get("updated") or md.get("publication_date"),
    )


async def search(client: httpx.AsyncClient, query: str, data_type: str, limit: int = 20) -> list[Dataset]:
    cleaned = _SPECIAL_RE.sub(" ", query).strip() or "*"
    q = f"({cleaned}) AND {TYPE_TERMS[data_type]}" if data_type in TYPE_TERMS else cleaned
    params = {"q": q, "type": "dataset", "size": limit, "sort": "bestmatch"}
    r = await client.get(f"{API}/records", params=params, headers=_headers())
    r.raise_for_status()
    hits = (r.json().get("hits") or {}).get("hits") or []

    results = []
    for h in hits:
        rtype = ((h.get("metadata") or {}).get("resource_type") or {}).get("type")
        if rtype and rtype != "dataset":  # au cas où le filtre "type" serait ignoré
            continue
        results.append(_to_dataset(h))
    return results


async def list_files(client: httpx.AsyncClient, record_id: str) -> tuple[list[RemoteFile], bool]:
    if not record_id.isdigit():
        raise ValueError("Identifiant Zenodo invalide")
    r = await client.get(f"{API}/records/{record_id}", headers=_headers())
    r.raise_for_status()
    entries = _file_entries(r.json().get("files"))
    files = [
        RemoteFile(name=f.get("key", "fichier"), size=f.get("size"), url=_file_url(record_id, f))
        for f in entries[:MAX_FILES]
    ]
    return files, len(entries) > MAX_FILES


def download_headers() -> dict[str, str]:
    return _headers()
