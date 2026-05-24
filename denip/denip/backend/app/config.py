from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = ROOT_DIR
load_dotenv(PROJECT_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(PROJECT_DIR / ".env"), extra="ignore")

    database_path: Path = Field(default=PROJECT_DIR / "db" / "quotalib.db")
    llm_provider: Literal["auto", "aliyun", "ark"] = Field(default="auto", alias="LLM_PROVIDER")
    aliyun_api_key: Optional[str] = Field(default=None, alias="ALIYUN_API_KEY")
    ark_api_key: Optional[str] = Field(default=None, alias="ARK_API_KEY")
    qwen_base_url: str = Field(default="https://dashscope.aliyuncs.com/compatible-mode/v1", alias="QWEN_BASE_URL")
    qwen_model: str = Field(default="qwen-plus", alias="QWEN_MODEL")
    ark_base_url: str = Field(default="https://ark.cn-beijing.volces.com/api/v3", alias="ARK_BASE_URL")
    ark_model: Optional[str] = Field(default=None, alias="ARK_MODEL")
    parse_confidence_threshold: float = Field(default=0.6, alias="PARSE_CONFIDENCE_THRESHOLD")
    default_candidate_limit: int = Field(default=30, alias="DEFAULT_CANDIDATE_LIMIT")


@lru_cache
def get_settings() -> Settings:
    return Settings()