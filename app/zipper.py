"""Télécharge les fichiers d'un dataset et les assemble dans un ZIP temporaire."""
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .config import MAX_ZIP_BYTES
from .models import RemoteFile
from .utils import safe_zip_path


class ZipTooLarge(Exception):
    pass


async def build_zip(
    client: httpx.AsyncClient,
    files: list[RemoteFile],
    folder: str,
    headers: dict[str, str],
    readme: str,
) -> Path:
    """Crée le ZIP sur disque et renvoie son chemin. L'appelant doit supprimer le fichier."""
    declared = sum(f.size or 0 for f in files)
    if declared > MAX_ZIP_BYTES:
        raise ZipTooLarge(declared)

    tmp = Path(tempfile.mkstemp(prefix="datafinder_", suffix=".zip")[1])
    written = 0
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as zf:
            zf.writestr(safe_zip_path(folder, "LISEZMOI_SOURCE.txt"), readme)
            for f in files:
                arcname = safe_zip_path(folder, f.name)
                async with client.stream("GET", f.url, headers=headers) as resp:
                    resp.raise_for_status()
                    with zf.open(arcname, "w", force_zip64=True) as dest:
                        async for chunk in resp.aiter_bytes(1024 * 256):
                            written += len(chunk)
                            if written > MAX_ZIP_BYTES:  # tailles absentes ou fausses
                                raise ZipTooLarge(written)
                            dest.write(chunk)
        return tmp
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def make_readme(source: str, dataset_id: str, page_url: str, license_: str | None, n_files: int) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return (
        "Fichiers téléchargés avec DataFinder\n"
        "====================================\n\n"
        f"Source      : {source}\n"
        f"Dataset     : {dataset_id}\n"
        f"Page        : {page_url}\n"
        f"Licence     : {license_ or 'non indiquée (vérifiez sur la page du dataset)'}\n"
        f"Fichiers    : {n_files}\n"
        f"Téléchargé  : {now}\n\n"
        "Respectez la licence du dataset et citez ses auteurs lorsque vous l'utilisez.\n"
    )
