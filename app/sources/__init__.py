"""Toutes les sources de recherche. Chaque module expose :
LABEL, KIND ("catalogue" ou "web"), HINT, available(), search(), list_files(), download_headers().
"""
from . import brave, google, huggingface, zenodo

SOURCES = {
    "huggingface": huggingface,
    "zenodo": zenodo,
    "google": google,
    "brave": brave,
}
