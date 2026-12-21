# DataFinder

Une plateforme pour trouver des datasets. L'utilisateur complète une phrase : « Je cherche *des images* sur *le manioc* et je veux *un ZIP* ». Le serveur interroge en même temps :

- les catalogues de datasets **Hugging Face** et **Zenodo** (gratuits, sans clé) ;
- les moteurs web **Google** (via SerpApi) et **Brave Search** (clé API requise).

Une IA optionnelle reformule la demande : elle traduit en anglais, garde les mots-clés utiles et devine le type de données. On peut donc écrire « photos de feuilles de manioc malades » en français ou en swahili.

## Installation

Il faut Python 3.10 ou plus récent.

```bash
cd datafinder
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

## Configuration des clés

```bash
cp .env.example .env
```

Ouvrez `.env` et remplissez seulement ce dont vous avez besoin. Sans aucune clé, la recherche marche déjà sur Hugging Face et Zenodo. Les sources sans clé apparaissent grisées dans l'interface.

**Pourquoi pas l'API officielle de Google ?** L'API Custom Search JSON de Google n'accepte plus de nouveaux clients et s'arrête le 1er janvier 2027. On passe donc par SerpApi, qui renvoie les résultats Google en JSON. Brave Search a son propre index du web.

**Pour l'IA**, deux possibilités :
- `ANTHROPIC_API_KEY` pour utiliser Claude ;
- toute API compatible OpenAI : OpenAI, Groq, ou **Ollama en local et gratuit** (`LLM_BASE_URL=http://localhost:11434/v1` et `LLM_MODEL=llama3.1`).

Si l'IA est absente ou en erreur, la recherche continue avec les mots tapés par l'utilisateur.

## Lancement

```bash
uvicorn app.main:app --reload
```

Ouvrez ensuite **http://localhost:8000** dans votre navigateur.
La documentation interactive de l'API se trouve sur **http://localhost:8000/docs**.

## Les routes de l'API

| Route | Rôle | Paramètres |
|---|---|---|
| `GET /api/search` | Cherche des datasets | `q` (mots-clés ou phrase), `type` (`tous`, `images`, `texte`, `tableau`, `audio`, `video`), `sources` (`huggingface,zenodo,google,brave` ; vide = toutes les sources configurées), `limit`, `ai` (`true`/`false`) |
| `GET /api/sources` | Liste les sources et indique si elles sont configurées | |
| `GET /api/config` | Indique si l'IA est active et la limite des ZIP | |
| `GET /api/files` | Liste les fichiers d'un dataset (catalogues seulement) | `source`, `id`, `ext` (optionnel, ex. `csv,json`) |
| `GET /api/zip` | Télécharge les fichiers en ZIP | `source`, `id`, `ext` (optionnel) |
| `GET /api/health` | Vérifie que le serveur tourne | |

Exemple : `http://localhost:8000/api/search?q=cassava&type=images`

## Toutes les variables

Elles se mettent dans `.env` ou dans l'environnement :

| Variable | Défaut | Rôle |
|---|---|---|
| `SERPAPI_API_KEY` | aucun | Active Google (via SerpApi) |
| `BRAVE_API_KEY` | aucun | Active Brave Search |
| `ANTHROPIC_API_KEY` | aucun | Active l'IA avec Claude |
| `OPENAI_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | aucun | Active l'IA avec une API compatible OpenAI |
| `LLM_PROVIDER` | automatique | `anthropic`, `openai` ou `none` |
| `HF_TOKEN` | aucun | Jeton Hugging Face : limites plus hautes et accès aux datasets « gated » que vous avez acceptés |
| `ZENODO_TOKEN` | aucun | Jeton Zenodo : limites de requêtes plus hautes |
| `MAX_ZIP_MB` | `500` | Taille maximale d'un ZIP créé par le serveur |
| `MAX_FILES` | `5000` | Nombre maximal de fichiers listés pour un dataset |
| `REQUEST_TIMEOUT` | `30` | Délai d'attente des requêtes vers les sources (secondes) |

## Structure du projet

```
datafinder/
├── app/
│   ├── main.py            # routes FastAPI
│   ├── config.py          # configuration
│   ├── models.py          # format commun des résultats
│   ├── utils.py           # fonctions utilitaires
│   ├── zipper.py          # création des ZIP
│   ├── llm.py             # reformulation des requêtes par IA
│   └── sources/
│       ├── huggingface.py # catalogue Hugging Face
│       ├── zenodo.py      # catalogue Zenodo
│       ├── google.py      # Google via SerpApi
│       ├── brave.py       # Brave Search
│       └── web_common.py  # code partagé des moteurs web
├── static/index.html      # l'interface web
└── tests/test_api.py      # tests (sans réseau)
```

## Tests

```bash
pip install pytest
pytest -q
```

## Ajouter une nouvelle source (Kaggle, data.gouv.fr…)

1. Créez `app/sources/ma_source.py` avec `LABEL`, `KIND` (`"catalogue"` ou `"web"`), `HINT`, et les fonctions `available()`, `search(client, query, data_type, limit)`, `list_files(client, id)` et `download_headers()`. Inspirez-vous de `zenodo.py` pour un catalogue, de `brave.py` pour un moteur web.
2. Ajoutez-la dans le dictionnaire `SOURCES` de `app/sources/__init__.py`.
3. Ajoutez son nom dans le type `SourceName` de `app/models.py` et une case à cocher dans `static/index.html`.

## À savoir

- **Résultats web** : ce sont des pages ou des fichiers trouvés sur le web. Le serveur ne les télécharge pas lui-même ; l'utilisateur les ouvre directement. Cela évite que n'importe qui puisse faire télécharger n'importe quelle adresse à votre serveur. Leur licence est à vérifier sur la page.
- **Licences** : chaque dataset a sa propre licence. Elle est affichée sur chaque résultat et copiée dans le fichier `LISEZMOI_SOURCE.txt` de chaque ZIP.
- **Gros datasets** : au-delà de `MAX_ZIP_MB`, le ZIP est refusé. L'utilisateur peut filtrer par extension ou utiliser les liens directs.
- **Datasets Hugging Face en `.parquet`** : beaucoup de datasets d'images stockent les images *dans* des fichiers parquet. Avec le filtre d'extension `jpg`, ils peuvent donc sembler vides.
"# mi-Finder" 
