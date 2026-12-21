"""DataFinder : API FastAPI qui cherche des datasets sur Hugging Face, Zenodo,
Google (via SerpApi) et Brave Search, liste leurs fichiers et peut les livrer en ZIP.

Lancement :  uvicorn app.main:app --reload
"""
import asyncio
from contextlib import asynccontextmanager
from itertools import zip_longest
from pathlib import Path

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import llm
from .config import MAX_ZIP_BYTES, MAX_ZIP_MB, REQUEST_TIMEOUT
from .models import DataType, FilesResponse, SearchResponse, SourceInfo, SourceName
from .sources import SOURCES
from .utils import ext_of, parse_ext_filter, safe_zip_path
from .zipper import ZipTooLarge, build_zip, make_readme

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Un seul client HTTP partagé pour toute l'application
    app.state.client = httpx.AsyncClient(
        timeout=REQUEST_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": "DataFinder/0.1 (+https://github.com/)"},
    )
    yield
    await app.state.client.aclose()


app = FastAPI(title="DataFinder", version="0.1.0", lifespan=lifespan)


def _client(request: Request) -> httpx.AsyncClient:
    return request.app.state.client


def _upstream_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code in (401, 403):
            return "Accès refusé par la source (dataset privé ou soumis à conditions)."
        if code == 404:
            return "Introuvable sur la source."
        if code == 429:
            return "Trop de requêtes vers la source, réessayez dans un instant."
        return f"La source a répondu avec l'erreur {code}."
    if isinstance(exc, httpx.TimeoutException):
        return "La source met trop de temps à répondre."
    if isinstance(exc, httpx.HTTPError):
        return "Impossible de joindre la source."
    return str(exc)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/sources", response_model=list[SourceInfo])
async def list_sources():
    """Sources connues et si elles sont utilisables (les moteurs web demandent une clé)."""
    return [
        SourceInfo(name=name, label=mod.LABEL, kind=mod.KIND, available=mod.available(), hint=mod.HINT)
        for name, mod in SOURCES.items()
    ]


@app.get("/api/config")
async def get_config():
    return {"ai_enabled": llm.enabled(), "zip_limit_bytes": MAX_ZIP_BYTES}


@app.get("/api/search", response_model=SearchResponse)
async def search(
    request: Request,
    q: str = Query(..., min_length=2, max_length=300, description="Mots-clés ou phrase"),
    type: DataType = Query("tous", description="Type de données recherché"),
    sources: str = Query("", description="Sources séparées par des virgules (vide = toutes celles configurées)"),
    limit: int = Query(20, ge=1, le=50),
    ai: bool = Query(True, description="Reformuler la requête avec l'IA si elle est configurée"),
):
    client = _client(request)
    asked = [s.strip() for s in sources.split(",") if s.strip() in SOURCES]
    wanted = [s for s in asked if SOURCES[s].available()]
    errors = {s: "Source non configurée : " + SOURCES[s].HINT for s in asked if s not in wanted}
    if not asked:
        wanted = [s for s, mod in SOURCES.items() if mod.available()]

    interpreted = await llm.interpret(client, q.strip()) if ai else None
    query_used = interpreted.query if interpreted else q.strip()
    effective_type = type
    if type == "tous" and interpreted and interpreted.data_type:
        effective_type = interpreted.data_type

    outcomes = await asyncio.gather(
        *(SOURCES[s].search(client, query_used, effective_type, limit) for s in wanted),
        return_exceptions=True,
    )

    catalog, web = [], []
    for name, outcome in zip(wanted, outcomes):
        if isinstance(outcome, Exception):
            errors[name] = _upstream_error(outcome)
        elif SOURCES[name].KIND == "catalogue":
            catalog.append(outcome)
        else:
            web.append(outcome)

    # On alterne les sources pour que chacune soit visible ; les catalogues passent avant le web
    def interleave(groups):
        return [d for group in zip_longest(*groups) for d in group if d is not None]

    merged, seen = [], set()
    for d in interleave(catalog) + interleave(web):
        if d.url not in seen:
            seen.add(d.url)
            merged.append(d)

    return SearchResponse(
        query=q,
        query_used=query_used,
        type=effective_type,
        interpreted=interpreted,
        results=merged,
        errors=errors,
    )


async def _get_files(request: Request, source: str, dataset_id: str, ext: str | None):
    if SOURCES[source].KIND != "catalogue":
        raise HTTPException(400, "Les résultats web ne passent pas par le serveur : ouvrez le lien directement.")
    try:
        files, truncated = await SOURCES[source].list_files(_client(request), dataset_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(502, _upstream_error(exc))
    wanted = parse_ext_filter(ext)
    if wanted:
        files = [f for f in files if ext_of(f.name) in wanted]
    return files, truncated


@app.get("/api/files", response_model=FilesResponse)
async def files(
    request: Request,
    source: SourceName,
    id: str = Query(..., min_length=1, max_length=200),
    ext: str | None = Query(None, description="Extensions à garder, ex. csv,json"),
):
    found, truncated = await _get_files(request, source, id, ext)
    return FilesResponse(
        source=source,
        id=id,
        files=found,
        total_bytes=sum(f.size or 0 for f in found),
        zip_limit_bytes=MAX_ZIP_BYTES,
        truncated=truncated,
    )


@app.get("/api/zip")
async def download_zip(
    request: Request,
    background: BackgroundTasks,
    source: SourceName,
    id: str = Query(..., min_length=1, max_length=200),
    ext: str | None = Query(None),
    license: str | None = Query(None, max_length=100, description="Licence affichée dans le LISEZMOI"),
):
    found, _ = await _get_files(request, source, id, ext)
    if not found:
        raise HTTPException(404, "Aucun fichier à télécharger pour ce dataset (ou ce filtre).")

    page = (
        f"https://huggingface.co/datasets/{id}" if source == "huggingface" else f"https://zenodo.org/records/{id}"
    )
    folder = safe_zip_path(id.replace("/", "__"))
    try:
        path = await build_zip(
            _client(request),
            found,
            folder=folder,
            headers=SOURCES[source].download_headers(),
            readme=make_readme(source, id, page, license, len(found)),
        )
    except ZipTooLarge:
        raise HTTPException(
            413,
            f"Ce dataset dépasse la limite de {MAX_ZIP_MB} Mo pour un ZIP. "
            "Filtrez par extension ou utilisez les liens directs.",
        )
    except Exception as exc:
        raise HTTPException(502, _upstream_error(exc))

    background.add_task(path.unlink, missing_ok=True)
    return FileResponse(path, media_type="application/zip", filename=f"{folder}.zip")


# L'interface web (doit être montée après les routes de l'API)
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
