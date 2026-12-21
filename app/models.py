"""Modèles communs à toutes les sources de données."""
from typing import Literal

from pydantic import BaseModel

DataType = Literal["tous", "images", "texte", "tableau", "audio", "video"]
SourceName = Literal["huggingface", "zenodo", "google", "brave"]


class Dataset(BaseModel):
    source: SourceName
    id: str
    title: str
    description: str = ""
    url: str
    license: str | None = None
    modalities: list[str] = []
    formats: list[str] = []
    downloads: int | None = None
    size_bytes: int | None = None
    updated: str | None = None
    # True si le serveur peut lister les fichiers et faire un ZIP (catalogues de datasets).
    downloadable: bool = True
    # True si l'URL pointe directement vers un fichier (résultat web en .csv, .zip…).
    direct_file: bool = False


class RemoteFile(BaseModel):
    name: str
    size: int | None = None
    url: str


class Interpretation(BaseModel):
    """Ce que l'IA a compris de la demande de l'utilisateur."""
    query: str
    data_type: DataType | None = None
    note: str = ""


class SourceInfo(BaseModel):
    name: SourceName
    label: str
    kind: Literal["catalogue", "web"]
    available: bool
    hint: str = ""


class SearchResponse(BaseModel):
    query: str
    query_used: str
    type: DataType
    interpreted: Interpretation | None = None
    results: list[Dataset]
    errors: dict[str, str] = {}


class FilesResponse(BaseModel):
    source: SourceName
    id: str
    files: list[RemoteFile]
    total_bytes: int
    zip_limit_bytes: int
    truncated: bool = False
