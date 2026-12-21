"""Petites fonctions utilitaires."""
import html
import re
from pathlib import PurePosixPath

# Extensions de fichiers associées à chaque type de données.
EXT_BY_TYPE: dict[str, set[str]] = {
    "images": {"jpg", "jpeg", "png", "gif", "bmp", "tif", "tiff", "webp", "svg"},
    "texte": {"txt", "md", "pdf", "doc", "docx", "jsonl", "xml", "conll"},
    "tableau": {"csv", "tsv", "xlsx", "xls", "parquet", "json", "arrow", "feather", "sav", "dta"},
    "audio": {"wav", "mp3", "flac", "ogg", "m4a"},
    "video": {"mp4", "avi", "mov", "mkv", "webm"},
}

_TAG_RE = re.compile(r"<[^>]+>")
_SPACES_RE = re.compile(r"\s+")


def strip_html(text: str | None, max_len: int = 400) -> str:
    """Retire les balises HTML et raccourcit le texte."""
    if not text:
        return ""
    clean = _SPACES_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", text))).strip()
    return clean if len(clean) <= max_len else clean[: max_len - 1].rstrip() + "…"


def ext_of(name: str) -> str:
    """Extension en minuscules, sans le point ('' s'il n'y en a pas)."""
    suffix = PurePosixPath(name).suffix
    return suffix[1:].lower() if suffix else ""


def types_from_exts(exts: set[str]) -> list[str]:
    """Déduit les types de données présents à partir des extensions."""
    return [t for t, known in EXT_BY_TYPE.items() if exts & known]


def safe_zip_path(*parts: str) -> str:
    """Construit un chemin sûr dans le ZIP (pas de '..', pas de chemin absolu)."""
    clean: list[str] = []
    for part in parts:
        for piece in PurePosixPath(part.replace("\\", "/")).parts:
            if piece in ("", ".", "..", "/"):
                continue
            clean.append(re.sub(r'[<>:"|?*\x00-\x1f]', "_", piece))
    return "/".join(clean) or "fichier"


def parse_ext_filter(ext: str | None) -> set[str]:
    """'csv, .json' -> {'csv', 'json'}"""
    if not ext:
        return set()
    return {e.strip().lstrip(".").lower() for e in ext.split(",") if e.strip()}
