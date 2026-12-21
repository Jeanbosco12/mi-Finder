"""Reformulation des requêtes par un modèle d'IA (optionnelle).

L'utilisateur peut écrire en français, en swahili ou de façon vague ("photos de feuilles
de manioc malades") : le modèle renvoie des mots-clés anglais courts, adaptés aux
catalogues de datasets, et devine le type de données.
"""
import json
import re

import httpx

from . import config
from .models import Interpretation

SYSTEM_PROMPT = """You turn a user's request for a dataset into a search query for dataset catalogs \
(Hugging Face, Zenodo) and web search engines.
Reply with ONLY a JSON object, no other text:
{"query": "<2 to 6 English keywords, no quotes, no operators>",
 "data_type": "<one of: tous, images, texte, tableau, audio, video>",
 "note": "<one short sentence in French saying how you understood the request>"}
Rules: translate to English; keep domain terms (species, languages, places); drop filler words \
such as "dataset", "je cherche", "données"; use "tous" when the type is unclear."""

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)
_VALID_TYPES = {"tous", "images", "texte", "tableau", "audio", "video"}


def enabled() -> bool:
    return config.LLM_PROVIDER in {"anthropic", "openai"} and bool(
        config.ANTHROPIC_API_KEY if config.LLM_PROVIDER == "anthropic" else (config.OPENAI_API_KEY or config.LLM_BASE_URL)
    )


async def _ask_anthropic(client: httpx.AsyncClient, text: str) -> str:
    r = await client.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": config.ANTHROPIC_API_KEY or "",
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": config.LLM_MODEL,
            "max_tokens": 200,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": text}],
        },
    )
    r.raise_for_status()
    return "".join(block.get("text", "") for block in r.json().get("content", []))


async def _ask_openai_compatible(client: httpx.AsyncClient, text: str) -> str:
    base = (config.LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")
    headers = {"Authorization": f"Bearer {config.OPENAI_API_KEY}"} if config.OPENAI_API_KEY else {}
    r = await client.post(
        f"{base}/chat/completions",
        headers=headers,
        json={
            "model": config.LLM_MODEL,
            "temperature": 0,
            "max_tokens": 200,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
        },
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def parse(raw: str) -> Interpretation | None:
    match = _JSON_RE.search(raw or "")
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    query = re.sub(r"\s+", " ", str(data.get("query", ""))).strip()[:200]
    if len(query) < 2:
        return None
    data_type = data.get("data_type") if data.get("data_type") in _VALID_TYPES else None
    return Interpretation(query=query, data_type=data_type, note=str(data.get("note", ""))[:300])


async def interpret(client: httpx.AsyncClient, text: str) -> Interpretation | None:
    """Renvoie None si l'IA est désactivée ou en cas d'erreur : la recherche continue alors
    avec les mots-clés d'origine."""
    if not enabled():
        return None
    try:
        if config.LLM_PROVIDER == "anthropic":
            raw = await _ask_anthropic(client, text)
        else:
            raw = await _ask_openai_compatible(client, text)
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        return None
    return parse(raw)
