"""Outils partagés par les moteurs de recherche web (Google via SerpApi, Brave)."""
from urllib.parse import urlparse

from ..models import Dataset, RemoteFile
from ..utils import EXT_BY_TYPE, ext_of, strip_html, types_from_exts

# Mots ajoutés à la requête pour viser des datasets du bon type
TYPE_HINT = {
    "tous": "dataset",
    "images": "image dataset",
    "texte": "text corpus dataset",
    "tableau": "dataset csv",
    "audio": "audio speech dataset",
    "video": "video dataset",
}

# Extensions qui indiquent un lien direct vers un fichier de données
DATA_EXTS = set().union(*EXT_BY_TYPE.values()) | {"zip", "gz", "tgz", "tar", "7z", "rar", "h5", "hdf5", "npz", "nc"}


def web_query(query: str, data_type: str) -> str:
    q = query.strip()
    hint = TYPE_HINT.get(data_type, "dataset")
    return q if "dataset" in q.lower() and data_type == "tous" else f"{q} {hint}"


def to_dataset(source: str, title: str, url: str, snippet: str | None, date: str | None = None) -> Dataset:
    path = urlparse(url).path
    ext = ext_of(path)
    direct = ext in DATA_EXTS
    return Dataset(
        source=source,
        id=url,
        title=strip_html(title, 200) or url,
        description=strip_html(snippet),
        url=url,
        modalities=types_from_exts({ext}) if direct else [],
        formats=[ext] if direct else [],
        updated=date,
        downloadable=False,
        direct_file=direct,
    )


async def no_files(*_args, **_kwargs) -> tuple[list[RemoteFile], bool]:
    raise ValueError("Les résultats web ne passent pas par le serveur : ouvrez le lien directement.")


def no_headers() -> dict[str, str]:
    return {}
