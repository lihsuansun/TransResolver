from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # 定義變數名稱與型別，Pydantic 會自動去 .env 找對應的 Key
    PROJECT_NAME: str = "AI Knowledge Assistant"
    OPENAI_API_KEY: str = ""
    DATABASE_URL: str = ""
    
    # 告訴 Pydantic 去哪裡讀取設定檔
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

# 實例化，全域使用這個 settings 物件
settings = Settings()