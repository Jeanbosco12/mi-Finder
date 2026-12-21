"""Tests sans réseau : les réponses de Hugging Face et Zenodo sont simulées.

Lancer :  pytest -q
"""
import io
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.utils import safe_zip_path

HF_SEARCH = [
    {
        "id": "demo/cassava-leaf",
        "downloads": 1200,
        "tags": ["license:cc-by-4.0", "modality:image", "format:parquet"],
        "description": "Images of <b>cassava</b> leaves",
        "lastModified": "2025-01-01T00:00:00Z",
    }
]
HF_TREE = [
    {"type": "directory", "path": "data"},
    {"type": "file", "path": ".gitattributes", "size": 10},
    {"type": "file", "path": "data/train.csv", "size": 11},
    {"type": "file", "path": "README.md", "size": 6},
]
ZENODO_SEARCH = {
    "hits": {
        "hits": [
            {
                "id": 123,
                "metadata": {
                    "title": "Cassava photos",
                    "description": "<p>Field photos</p>",
                    "license": {"id": "cc-by-4.0"},
                    "resource_type": {"type": "dataset"},
                },
                "files": [{"key": "img.jpg", "size": 5, "links": {"self": "https://zenodo.org/api/records/123/files/img.jpg/content"}}],
                "links": {"self_html": "https://zenodo.org/records/123"},
                "stats": {"downloads": 7},
            },
            {"id": 999, "metadata": {"title": "Un article", "resource_type": {"type": "publication"}}},
        ]
    }
}


def handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if "huggingface.co/api/datasets/demo/cassava-leaf/tree" in url:
        return httpx.Response(200, json=HF_TREE)
    if "huggingface.co/api/datasets" in url:
        return httpx.Response(200, json=HF_SEARCH)
    if "huggingface.co/datasets/demo/cassava-leaf/resolve/main/data/train.csv" in url:
        return httpx.Response(200, content=b"a,b\n1,2\n3,4")
    if "huggingface.co/datasets/demo/cassava-leaf/resolve/main/README.md" in url:
        return httpx.Response(200, content=b"# demo")
    if url.startswith("https://zenodo.org/api/records?"):
        return httpx.Response(200, json=ZENODO_SEARCH)
    if url.startswith("https://zenodo.org/api/records/123"):
        return httpx.Response(200, json=ZENODO_SEARCH["hits"]["hits"][0])
    return httpx.Response(404)


@pytest.fixture()
def client():
    with TestClient(app) as c:
        app.state.client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True)
        yield c


def test_search_merges_sources(client):
    r = client.get("/api/search", params={"q": "cassava leaf", "type": "images"})
    assert r.status_code == 200
    data = r.json()
    assert data["errors"] == {}
    assert [d["source"] for d in data["results"]] == ["huggingface", "zenodo"]  # la publication est écartée
    hf, zen = data["results"]
    assert hf["license"] == "cc-by-4.0" and hf["modalities"] == ["images"]
    assert hf["description"] == "Images of cassava leaves"
    assert zen["formats"] == ["jpg"] and zen["modalities"] == ["images"]


def test_search_reports_failing_source(client):
    def broken(request):
        if "zenodo" in str(request.url):
            return httpx.Response(503)
        return handler(request)

    app.state.client = httpx.AsyncClient(transport=httpx.MockTransport(broken))
    data = client.get("/api/search", params={"q": "cassava"}).json()
    assert len(data["results"]) == 1
    assert "zenodo" in data["errors"]


def test_files_and_ext_filter(client):
    data = client.get("/api/files", params={"source": "huggingface", "id": "demo/cassava-leaf"}).json()
    assert [f["name"] for f in data["files"]] == ["data/train.csv", "README.md"]
    assert data["total_bytes"] == 17
    data = client.get("/api/files", params={"source": "huggingface", "id": "demo/cassava-leaf", "ext": ".csv"}).json()
    assert [f["name"] for f in data["files"]] == ["data/train.csv"]


def test_invalid_id_rejected(client):
    r = client.get("/api/files", params={"source": "zenodo", "id": "../etc"})
    assert r.status_code == 400


def test_zip_contents(client):
    r = client.get("/api/zip", params={"source": "huggingface", "id": "demo/cassava-leaf", "license": "cc-by-4.0"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = sorted(zf.namelist())
    assert names == [
        "demo__cassava-leaf/LISEZMOI_SOURCE.txt",
        "demo__cassava-leaf/README.md",
        "demo__cassava-leaf/data/train.csv",
    ]
    assert zf.read("demo__cassava-leaf/data/train.csv") == b"a,b\n1,2\n3,4"
    assert "cc-by-4.0" in zf.read("demo__cassava-leaf/LISEZMOI_SOURCE.txt").decode()


def test_zip_too_large(client, monkeypatch):
    monkeypatch.setattr("app.zipper.MAX_ZIP_BYTES", 5)
    r = client.get("/api/zip", params={"source": "huggingface", "id": "demo/cassava-leaf"})
    assert r.status_code == 413


def test_safe_zip_path():
    assert safe_zip_path("ds", "../../etc/passwd") == "ds/etc/passwd"
    assert safe_zip_path("ds", "/abs/x.csv") == "ds/abs/x.csv"


def test_homepage(client):
    r = client.get("/")
    assert r.status_code == 200 and "DataFinder" in r.text


# ---------- Moteurs web et IA ----------

BRAVE_JSON = {"web": {"results": [
    {"title": "Cassava <strong>dataset</strong>", "url": "https://example.org/cassava.csv", "description": "CSV file"},
    {"title": "Cassava page", "url": "https://example.org/about", "description": "A page"},
]}}
SERP_JSON = {"organic_results": [
    {"title": "Cassava images", "link": "https://example.com/cassava.zip", "snippet": "zip archive"},
    {"title": "Doublon Brave", "link": "https://example.org/about", "snippet": "même URL"},
]}


def web_handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if "api.search.brave.com" in url:
        assert request.headers["X-Subscription-Token"] == "brave-key"
        return httpx.Response(200, json=BRAVE_JSON)
    if "serpapi.com" in url:
        assert "api_key=serp-key" in url
        return httpx.Response(200, json=SERP_JSON)
    if "api.anthropic.com" in url:
        return httpx.Response(200, json={"content": [{"type": "text", "text":
            '{"query": "cassava leaf disease", "data_type": "images", "note": "Images de feuilles de manioc."}'}]})
    return handler(request)


@pytest.fixture()
def web_client(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "BRAVE_API_KEY", "brave-key")
    monkeypatch.setattr(config, "SERPAPI_API_KEY", "serp-key")
    with TestClient(app) as c:
        app.state.client = httpx.AsyncClient(transport=httpx.MockTransport(web_handler))
        yield c


def test_sources_endpoint_shows_missing_keys(client):
    data = {s["name"]: s for s in client.get("/api/sources").json()}
    assert data["huggingface"]["available"] and data["zenodo"]["available"]
    assert not data["google"]["available"] and "SERPAPI_API_KEY" in data["google"]["hint"]


def test_unconfigured_web_source_reported(client):
    data = client.get("/api/search", params={"q": "cassava", "sources": "huggingface,brave"}).json()
    assert "brave" in data["errors"] and len(data["results"]) == 1


def test_web_results_after_catalogues_and_deduplicated(web_client):
    data = web_client.get("/api/search", params={"q": "cassava", "ai": "false"}).json()
    sources = [d["source"] for d in data["results"]]
    assert sources[:2] == ["huggingface", "zenodo"]
    urls = [d["url"] for d in data["results"]]
    assert len(urls) == len(set(urls)) == 5
    csv = next(d for d in data["results"] if d["url"].endswith(".csv"))
    assert csv["direct_file"] and not csv["downloadable"] and csv["title"] == "Cassava dataset"


def test_web_results_cannot_be_zipped(web_client):
    r = web_client.get("/api/zip", params={"source": "brave", "id": "https://example.org/cassava.csv"})
    assert r.status_code == 400


def test_ai_rewrites_query(web_client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "ant-key")
    data = web_client.get("/api/search", params={"q": "photos de feuilles de manioc malades", "sources": "huggingface"}).json()
    assert data["query_used"] == "cassava leaf disease"
    assert data["type"] == "images"
    assert data["interpreted"]["note"].startswith("Images")


def test_ai_failure_falls_back_to_raw_query(web_client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "x")  # api.openai.com -> 404 dans le mock
    data = web_client.get("/api/search", params={"q": "cassava", "sources": "huggingface"}).json()
    assert data["query_used"] == "cassava" and data["interpreted"] is None


def test_llm_parse_tolerates_extra_text():
    from app.llm import parse
    got = parse('Voici : {"query": "swahili speech", "data_type": "audio", "note": "ok"} merci')
    assert got.query == "swahili speech" and got.data_type == "audio"
    assert parse("pas de json") is None
    assert parse('{"query": "x", "data_type": "nimporte"}') is None
