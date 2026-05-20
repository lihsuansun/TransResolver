# Translation-Linkage Service

Resolve a translated book back to its original edition, for Taiwan Traditional
Chinese readers. Type a 中文 title (e.g. `沼澤女孩`) and get the original work
back (`Where the Crawdads Sing`, English) — even though translated titles are
re-invented and don't string-match their originals.

## Architecture

```
   ┌─────────────┐      GET /resolve?title=沼澤女孩      ┌──────────────────┐
   │  Streamlit  │ ───────────────────────────────────▶ │   FastAPI app    │
   │  (frontend) │ ◀─────────────────────────────────── │   app/main.py    │
   └─────────────┘        Work JSON (or null)            └────────┬─────────┘
                                                                  │
                                                  resolver.resolve(session, title)
                                                                  │  LIKE %title%
                                                                  ▼
                                              ┌───────────────────────────────────┐
                                              │  Postgres (sync, psycopg2)          │
                                              │                                     │
                                              │   Work 1 ──┬── Edition (zh-TW 沼澤..)│
                                              │  (original)│                        │
                                              │   Work 2 ──┼── Edition (zh-TW 檢查表)│
                                              │            └── Edition (zh-TW 清單..)│
                                              └───────────────────────────────────┘
                                                  ▲
                                       loader.load_test_set(csv)  ── python -m app.seed
```

One `Work` (the original) has many `Edition`s. Editions are language-neutral
(`language`, `title`, `author`, `isbn`), so 檢查表 and 清單革命 both point at the
same `The Checklist Manifesto` Work — that one-to-many link is the core of the
project.

## Layout

```
app/
  main.py            FastAPI app + router wiring
  models.py          Work / Edition SQLModel tables
  api/resolve.py     GET /resolve?title=
  api/health.py      GET /health
  services/resolver.py   title -> Work (LIKE match)
  services/loader.py     CSV -> Work + Edition (dedups originals)
  core/config.py     settings (DATABASE_URL, etc.)
  core/database.py   sync engine + get_session dependency
  seed.py            create tables + load test_set.csv
alembic/             migrations (0001 creates work + edition)
streamlit_app.py     frontend
tests/               11 tests, ~96% coverage
test_set.csv         starter curated 中文 -> original pairs
```

## Run locally

### Quick peek (SQLite, no Postgres)

```bash
uv sync
echo 'DATABASE_URL=sqlite:///./dev.db' > .env
uv run python -m app.seed                 # create tables + load test_set.csv
uv run uvicorn app.main:app --reload      # API at http://localhost:8000
uv run streamlit run streamlit_app.py     # frontend at http://localhost:8501
```

Try `/docs` (Swagger UI) or `curl 'http://localhost:8000/resolve?title=沼澤女孩'`.

### Full (Postgres via Docker)

```bash
cp .env.example .env                       # uses the docker-compose Postgres URL
docker compose up -d                       # Postgres on :5432
uv run alembic upgrade head                # apply migrations
uv run python -m app.seed                  # load test_set.csv
uv run uvicorn app.main:app --reload
```

## Tests

```bash
uv run pytest                              # 11 tests
uv run pytest --cov=app --cov-report=term-missing
```

## Deploy (Render)

`render.yaml` is a Blueprint: a free web service (runs `alembic upgrade head`
then uvicorn) plus a free Postgres. `DATABASE_URL` is injected from the managed
database; `config.py` normalizes Render's `postgres://` scheme to
`postgresql+psycopg2://` automatically.

1. Push to GitHub, create a Render Blueprint from this repo.
2. After first deploy, seed once from the Render shell: `uv run python -m app.seed`.
3. Frontend: deploy `streamlit_app.py` to Streamlit Community Cloud and set
   `API_URL` to the Render API URL.
