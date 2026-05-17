from pathlib import Path
import random

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Auto Research Assistant"
    app_host: str = "127.0.0.1"
    app_port: int = 8005
    database_url: str = "sqlite+aiosqlite:///./data/research.db"
    faiss_index_path: str = "./data/faiss.index"
    evidence_root: str = "./data/topics"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    max_papers: int = 15

    serper_api_key: str | None = None
    tinyfish_api_key: str | None = None
    tavily_api_key: str | None = None
    tavily_search_api_key: str | None = None
    groq_api_key: str | None = None
    groq_api_keys: str | None = None
    groq_model: str = "llama-3.1-70b-versatile"
    groq_models: str | None = None
    gemini_api_key: str | None = None
    gemini_api_keys: str | None = None
    gemini_models: str | None = None

    scholarly_enabled: bool = True
    findpapers_enabled: bool = True
    litstudy_enabled: bool = True
    pypaperbot_enabled: bool = False
    pybliometrics_enabled: bool = False

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    def ensure_data_dir(self) -> None:
        Path("data").mkdir(parents=True, exist_ok=True)
        Path(self.evidence_root).mkdir(parents=True, exist_ok=True)

    @property
    def effective_tavily_api_key(self) -> str | None:
        return self.tavily_api_key or self.tavily_search_api_key

    @property
    def groq_key_list(self) -> list[str]:
        return self._combine_csv(self.groq_api_key, self.groq_api_keys)

    @property
    def gemini_key_list(self) -> list[str]:
        return self._combine_csv(self.gemini_api_key, self.gemini_api_keys)

    @property
    def groq_model_list(self) -> list[str]:
        return self._split_csv(self.groq_models, self.groq_model)

    @property
    def gemini_model_list(self) -> list[str]:
        return self._split_csv(self.gemini_models, "gemini-2.0-flash")

    def llm_candidates(self) -> list[tuple[str, str, str]]:
        candidates: list[tuple[str, str, str]] = []
        for key in self.groq_key_list:
            for model in self.groq_model_list:
                candidates.append(("groq", key, model))
        for key in self.gemini_key_list:
            for model in self.gemini_model_list:
                candidates.append(("gemini", key, model))
        random.shuffle(candidates)
        return candidates

    def _split_csv(self, value: str | None, fallback: str | None = None) -> list[str]:
        raw = value or fallback or ""
        return [item.strip() for item in raw.split(",") if item.strip()]

    def _combine_csv(self, *values: str | None) -> list[str]:
        seen: set[str] = set()
        items: list[str] = []
        for value in values:
            for item in self._split_csv(value):
                if item not in seen:
                    seen.add(item)
                    items.append(item)
        return items


settings = Settings()
