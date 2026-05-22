# Translation-Linkage Service

A side project for Taiwan Traditional Chinese readers: type a Chinese book title
and find its original — or go the other way and type an English title to find
the Chinese edition. Works across languages (English, Japanese, French…).

```
沼澤女孩  ──►  Where the Crawdads Sing
原子習慣  ──►  Atomic Habits
Atomic Habits  ──►  原子習慣：細微改變帶來巨大成就的實證法則
James Clear  ──►  [all zh-TW editions by this author]
```

## Why this is hard

Translated titles are **re-invented**, not transliterated.
*Where the Crawdads Sing* becomes *沼澤女孩* ("swamp girl"); the two strings
share zero characters and no substring matches. Standard full-text search
simply fails.

The deeper challenge: **Taiwan's zh-TW book records don't include a link to
the original work**. The government ISBN registry records that a book *is* a
translation, but not *what* it translates. Bridging that gap requires
cross-lingual entity resolution — matching the Chinese edition to its
original using author similarity, language signals, ISBN lookups, and
heuristic scoring.

The current implementation covers the curated test set end-to-end via a DB
lookup. Extending live resolution to arbitrary new titles is the next
architectural step (Sprint E: multilingual embeddings + Chinese-edition-page
extraction for the `原文書名` metadata field).

## Architecture

```
   ┌─────────────┐    GET /resolve?title=沼澤女孩     ┌──────────────────┐
   │  Streamlit  │ ─────────────────────────────────▶ │   FastAPI app    │
   │  (frontend) │ ◀───────────────────────────────── │   app/main.py    │
   └─────────────┘   ResolveResponse (status/conf/ev)  └────────┬─────────┘
                                                                │
                                                     resolution pipeline
                                                                │
                                          ┌─────────────────────▼──────────────────────┐
                                          │  1. DB lookup (Edition → Work already linked) │
                                          │     — bidirectional: CJK title or Latin title │
                                          │  2. OpenLibrary title search (fails for zh)   │
                                          │  3. Google Books API (free, no auth)           │
                                          │  4. Google Custom Search → Amazon → OL verify  │
                                          │  5. 博客來 per-query (needs Playwright)         │
                                          └─────────────────────┬──────────────────────┘
                                                                │ persist on hit
                                                                ▼
                                          ┌─────────────────────────────────────────────┐
                                          │  Postgres (sync psycopg2)                    │
                                          │                                              │
                                          │  Work ──┬── Edition (zh-TW 沼澤女孩)         │
                                          │         │     └── CandidateLink (conf 0.94)  │
                                          │         └── Edition (zh-TW 爬行者之歌)        │
                                          └─────────────────────────────────────────────┘
```

One `Work` (the original) has many `Edition`s. The resolver finds the original
via external APIs, scores each candidate (author similarity + language match +
ISBN + year), and links the best above the confidence threshold. Results are
persisted so repeat queries skip the API call.

## Search modes

| Input | Direction | Example |
|---|---|---|
| Chinese title | Forward → original | `原子習慣` → *Atomic Habits* |
| Original title | Reverse → zh-TW editions | `Atomic Habits` → 原子習慣… |
| Author name (either language) | Author lookup | `James Clear` or `詹姆斯‧克利爾` |

Press **Enter** or click 查詢 to submit.

## Layout

```
app/
  main.py                FastAPI app + router wiring
  models.py              Work / Edition / CandidateLink SQLModel tables
  api/
    resolve.py           GET /resolve (bidirectional), POST /rate
  services/
    resolver.py          resolve_edition(): Edition → CandidateLink → Work
    scoring.py           score(query, candidate) → (confidence, evidence)
    openlibrary.py       OpenLibrary search client
    googlebooks.py       Google Books API fallback
    amazon_finder.py     Google Custom Search → Amazon → OL verify
    booktw.py            博客來 per-query stub (needs Playwright)
    loader.py            CSV → Work + Edition (load_test_set, load_isbn_csv)
    harness.py           accuracy harness against curated test_set
  schemas/
    resolve.py           ResolveResponse Pydantic model
  core/
    config.py            Settings (DATABASE_URL, GOOGLE_*, APP_ENV)
    database.py          sync engine + get_session dependency
  seed.py                dev-only: create tables + load test_set.csv
alembic/                 migrations (0001–0004)
scripts/
  load_gov_csv.py        batch load 全國新書資訊網 CSV with publisher/category filter
  run_harness.py         run accuracy harness against test_set
streamlit_app.py         Streamlit frontend with bidirectional search + rating buttons
tests/                   59 tests, ~96% coverage
test_set.csv             hand-curated 12 zh-TW → original pairs (ground truth)
```

## Run locally

```bash
cp .env.example .env          # set DATABASE_URL + optional GOOGLE_SEARCH_* keys
brew services start postgresql@16   # or: docker compose up -d
uv run alembic upgrade head   # apply migrations (0001–0004)
uv run python -m app.seed     # dev-only: load test_set.csv ground truth
uv run uvicorn app.main:app --reload      # API at http://localhost:8000
uv run streamlit run streamlit_app.py     # frontend at http://localhost:8501
```

Try `/docs` (Swagger UI) or:
```bash
curl 'http://localhost:8000/resolve?title=原子習慣'
curl 'http://localhost:8000/resolve?title=Atomic+Habits'
curl 'http://localhost:8000/resolve?title=James+Clear'
```

To load the government ISBN CSV (translated books from 全國新書資訊網):
```bash
uv run python scripts/load_gov_csv.py     # loads ~157 books (filtered by publisher/category)
```

### Optional: Google Custom Search (Amazon pipeline)

Set in `.env` to enable the Google → Amazon → OL fallback step:
```
GOOGLE_SEARCH_API_KEY=...
GOOGLE_SEARCH_CX=...          # Programmable Search Engine ID
```

Without these keys the step is silently skipped; the other fallbacks still run.

## Tests

```bash
uv run pytest                              # 59 tests
uv run pytest --cov=app --cov-report=term-missing
```

## Deploy (Render + Streamlit Cloud)

`render.yaml` is a Blueprint: a free web service (runs `alembic upgrade head`
then uvicorn) plus a free Postgres. `DATABASE_URL` is injected automatically;
`config.py` normalizes Render's `postgres://` scheme to `postgresql+psycopg2://`.

1. Push to GitHub, create a Render Blueprint from this repo.
2. `app.seed` is blocked in production (`APP_ENV=production`). To load data,
   run from your local machine pointing at the Render DB URL:
   ```bash
   DATABASE_URL=<render-db-url> uv run python scripts/load_gov_csv.py
   ```
3. Frontend: deploy `streamlit_app.py` to Streamlit Community Cloud and set
   `API_URL` environment variable to the Render API URL.
