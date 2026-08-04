from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://techscout:techscout@localhost:5432/techscout"
    openai_api_key: str = ""
    openai_model: str = "gpt-5-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    brave_search_api_key: str = ""
    github_token: str = ""
    max_task_seconds: int = 180
    max_replans: int = 2
    max_research_concurrency: int = 3
    frontend_origin: str = "http://localhost:5173"
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    @property
    def checkpoint_url(self) -> str:
        return self.database_url.replace("+psycopg", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()

