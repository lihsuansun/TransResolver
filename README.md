# 中文書 ↔ 原文書查詢

A side project for Taiwan Traditional Chinese readers: type a Chinese book title
and find its original — or go the other way and type an English title to find
the Chinese edition. Works across languages (English, Japanese, French…).

```
原子習慣  ──►  Atomic Habits
快思慢想  ──►  Thinking Fast and Slow
Atomic Habits  ──►  原子習慣：細微改變帶來巨大成就的實證法則
James Clear  ──►  [all zh-TW editions by this author]
```

## Why this is hard

Translated titles are **re-invented**, not transliterated.
*Where the Crawdads Sing* becomes *沼澤女孩* ("swamp girl"); the two strings
share zero characters and no substring match is possible. Standard full-text
search simply fails.

The deeper challenge: **Taiwan's zh-TW book records don't include a link to
the original work**. The government ISBN registry records that a book *is* a
translation, but not *what* it translates. Bridging that gap requires
cross-lingual entity resolution — matching the Chinese edition to its
original using author similarity, language signals, ISBN, and heuristic
scoring rather than any direct metadata link.

### What was tried for live resolution

Several external APIs were evaluated for resolving arbitrary (unseeded) titles:

| API | Outcome |
|---|---|
| **OpenLibrary** `/search.json?title=…` | Returns 0 results for Chinese queries — their index simply has no zh-TW coverage |
| **Google Books API** (free, no auth) | Searching by Chinese title returns Chinese-language results, not the original work |
| **Google Custom Search → Amazon** | Finds the original book page and extracts title + cover; works as a demo fallback but the Custom Search API sunsets January 2027 |
| **博客來 per-query** | Each product page has an `原文書名` field — the most reliable signal. Requires Playwright for JS-rendered pages; scaffolded but not yet activated |

The core architectural insight from this exploration: searching *forward* from a Chinese title will always surface Chinese books. The reliable path is to start from a Chinese-edition page that already carries `原文書名` metadata, then validate outward — rather than searching inward from the title string.

## Architecture

```
   ┌─────────────┐    GET /resolve?title=原子習慣     ┌──────────────────┐
   │  Streamlit  │ ──────────────────────────────────▶│   FastAPI app    │
   │  (frontend) │ ◀────────────────────────────────── │   app/main.py    │
   └─────────────┘   ResolveResponse (status/conf/ev)  └────────┬─────────┘
                                                                │
                                          ┌─────────────────────▼──────────────────────┐
                                          │  1. DB lookup — bidirectional               │
                                          │     CJK title  → find Edition → Work        │
                                          │     Latin title → find Work → zh Editions   │
                                          │  2. Live fallback chain (forward only):      │
                                          │     OpenLibrary → Google Books → Amazon      │
                                          └─────────────────────┬──────────────────────┘
                                                                │ persist on hit
                                                                ▼
                                          ┌─────────────────────────────────────────────┐
                                          │  Postgres                                    │
                                          │  Work ──┬── Edition (zh-TW 原子習慣)         │
                                          │         │     └── CandidateLink (conf 0.87)  │
                                          │         └── Edition (zh-TW 深度工作力)        │
                                          └─────────────────────────────────────────────┘
```

One `Work` (the original) has many `Edition`s. Resolved results are persisted
so repeat queries skip the API call.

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
  seed.py                dev-only: create tables + load data/test_set.csv
alembic/                 migrations (0001–0006)
scripts/
  load_gov_csv.py        batch load 全國新書資訊網 CSV with publisher/category filter
  run_harness.py         run accuracy harness against test_set
streamlit_app.py         Streamlit frontend with bidirectional search + rating buttons
tests/                   59 tests, ~96% coverage
data/
  test_set.csv           hand-curated 12 zh-TW → original pairs (ground truth)
  202603_isbn.csv        全國新書資訊網 ISBN CSV (2026 Q1, ~157 translated books)
```

## Run locally

```bash
cp .env.example .env          # set DATABASE_URL + optional GOOGLE_SEARCH_* keys
brew services start postgresql@16   # or: docker compose up -d
uv run alembic upgrade head   # apply migrations
uv run python -m app.seed     # dev-only: load data/test_set.csv ground truth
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
uv run python scripts/load_gov_csv.py     # loads ~157 books from data/202603_isbn.csv (filtered by publisher/category)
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
uv run pytest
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
   `API_URL` to the Render API URL.
