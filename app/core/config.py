from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Translation-Linkage Service"
    # Sync Postgres driver (psycopg2). Override via .env for real DBs; tests
    # override the get_session dependency, so this URL is never connected to
    # during pytest — it only needs to be a well-formed URL at import time.
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/trans_resolver"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
