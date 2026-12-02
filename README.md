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

## How it works

Chinese titles are often re-invented rather than translated (*沼澤女孩* is
*Where the Crawdads Sing*), so the pairs are collected and checked by hand in
`data/books.csv`. The site only answers with books on that list; anything else
is shown as not listed yet. The list keeps growing.

## Search modes

| Input | Direction | Example |
|---|---|---|
| Chinese title | Forward → original | `原子習慣` → *Atomic Habits* |
| Original title | Reverse → zh-TW editions | `Atomic Habits` → 原子習慣… |
| Original author name | Author lookup | `James Clear` |

Press **Enter** or click 查詢 to submit.

## Run locally

```bash
cp .env.example .env          # set DATABASE_URL
brew services start postgresql@16   # or: docker compose up -d
uv run alembic upgrade head   # apply migrations
uv run python -m app.seed     # dev-only: load data/books.csv
uv run uvicorn app.main:app --reload      # API at http://localhost:8000
uv run streamlit run streamlit_app.py     # frontend at http://localhost:8501
```

Try `/docs` (Swagger UI) or:
```bash
curl 'http://localhost:8000/resolve?title=原子習慣'
curl 'http://localhost:8000/resolve?title=Atomic+Habits'
curl 'http://localhost:8000/resolve?title=James+Clear'
```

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
   DATABASE_URL=<render-db-url> uv run python -m app.seed
   ```
3. Frontend: deploy `streamlit_app.py` to Streamlit Community Cloud and set
   `API_URL` to the Render API URL.
