from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Translation-Linkage Service"
    APP_ENV: str = "development"
    GOOGLE_SEARCH_API_KEY: str = ""
    GOOGLE_SEARCH_CX: str = ""
    # Sync Postgres driver (psycopg2). Override via .env for real DBs; tests
    # override the get_session dependency, so this URL is never connected to
    # during pytest — it only needs to be a well-formed URL at import time.
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/trans_resolver"
    # Comma-separated browser origins allowed to call the API (the static
    # frontend). Defaults to the Vite dev server; set the real site in prod.
    CORS_ORIGINS: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @field_validator("DATABASE_URL")
    @classmethod
    def _force_psycopg2_driver(cls, v: str) -> str:
        # Render/Heroku hand out postgres:// (or postgresql://) URLs, but
        # SQLAlchemy 2.0 needs an explicit driver. Normalize so deploy works.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg2://" + v[len(prefix) :]
        return v


settings = Settings()
