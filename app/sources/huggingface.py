"""Recherche et listing de fichiers sur le Hugging Face Hub (API publique)."""
import asyncio
import re
from urllib.parse import quote

import httpx

from ..config import HF_TOKEN, MAX_FILES
from ..models import Dataset, RemoteFile
from ..utils import strip_html

LABEL = "Hugging Face"
KIND = "catalogue"
HINT = ""


def available() -> bool:
    return True


API = "https://huggingface.co/api"
SITE = "https://huggingface.co/datasets"

# Type demandé par l'utilisateur -> tag "modality" de Hugging Face
TYPE_TO_MODALITY = {
    "images": "image",
    "texte": "text",
    "tableau": "tabular",
    "audio": "audio",
    "video": "video",
}
MODALITY_TO_TYPE = {v: k for k, v in TYPE_TO_MODALITY.items()}

_ID_RE = re.compile(r"^[\w.-]+(/[\w.-]+)?$")


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {HF_TOKEN}"} if HF_TOKEN else {}


def _first(value):
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _to_dataset(d: dict) -> Dataset:
    tags: list[str] = d.get("tags") or []
    card: dict = d.get("cardData") or {}

    def tag_values(prefix: str) -> list[str]:
        return [t.split(":", 1)[1] for t in tags if t.startswith(prefix + ":")]

    licenses = tag_values("license") or ([str(_first(card.get("license")))] if card.get("license") else [])
    ds_id = d.get("id") or d.get("_id", "")
    return Dataset(
        source="huggingface",
        id=ds_id,
        title=card.get("pretty_name") or ds_id,
        description=strip_html(d.get("description")),
        url=f"{SITE}/{ds_id}",
        license=licenses[0] if licenses else None,
        modalities=[MODALITY_TO_TYPE.get(m, m) for m in tag_values("modality")],
        formats=tag_values("format"),
        downloads=d.get("downloads"),
        updated=d.get("lastModified"),
    )


async def _search_once(client: httpx.AsyncClient, term: str, data_type: str, limit: int) -> list[dict]:
    params = [
        ("search", term),
        ("limit", str(limit)),
        ("sort", "downloads"),
        ("direction", "-1"),
        ("full", "true"),
    ]
    if data_type in TYPE_TO_MODALITY:
        params.append(("filter", f"modality:{TYPE_TO_MODALITY[data_type]}"))
    r = await client.get(f"{API}/datasets", params=params, headers=_headers())
    r.raise_for_status()
    return r.json()


async def search(client: httpx.AsyncClient, query: str, data_type: str, limit: int = 20) -> list[Dataset]:
    """La recherche de HF porte surtout sur le nom du dataset : on cherche la phrase
    entière, puis chaque mot séparément, et on classe selon le nombre de mots trouvés."""
    words = [w for w in re.split(r"\W+", query.lower()) if len(w) > 2][:4]
    terms = [query] + (words if len(words) > 1 else [])
    batches = await asyncio.gather(*(_search_once(client, t, data_type, limit) for t in terms))

    seen: dict[str, dict] = {}
    for batch in batches:
        for d in batch:
            seen.setdefault(d.get("id", ""), d)

    def score(d: dict) -> tuple[int, int]:
        haystack = f"{d.get('id', '')} {d.get('description') or ''}".lower()
        return (sum(w in haystack for w in words), d.get("downloads") or 0)

    ranked = sorted(seen.values(), key=score, reverse=True)
    return [_to_dataset(d) for d in ranked[:limit]]


async def list_files(client: httpx.AsyncClient, dataset_id: str) -> tuple[list[RemoteFile], bool]:
    """Liste les fichiers d'un dataset. Renvoie (fichiers, liste_tronquée)."""
    if not _ID_RE.match(dataset_id):
        raise ValueError("Identifiant Hugging Face invalide")

    url: str | None = f"{API}/datasets/{dataset_id}/tree/main"
    params: dict | None = {"recursive": "true"}
    files: list[RemoteFile] = []
    while url:
        r = await client.get(url, params=params, headers=_headers())
        r.raise_for_status()
        for entry in r.json():
            path = entry.get("path", "")
            if entry.get("type") != "file" or path == ".gitattributes":
                continue
            files.append(
                RemoteFile(
                    name=path,
                    size=entry.get("size"),
                    url=f"{SITE}/{dataset_id}/resolve/main/{quote(path)}",
                )
            )
            if len(files) >= MAX_FILES:
                return files, True
        url = r.links.get("next", {}).get("url")  # pagination
        params = None
    return files, False


def download_headers() -> dict[str, str]:
    return _headers()
