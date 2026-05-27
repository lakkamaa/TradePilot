from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "TradePilot"
    database_path: Path = Path("data/tradepilot.duckdb")
    strategy_version: str = "v0.1"
    score_config_version: str = "2026-05-26"
    account_equity: float = 33000.0
    risk_profile: str = "balanced_aggressive"

    tushare_token: SecretStr | None = None
    jqdata_username: str | None = None
    jqdata_password: SecretStr | None = None

    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None

    fixed_refresh_times: str = "10:30,12:00,14:30"

    @property
    def has_tushare(self) -> bool:
        return bool(self.tushare_token and self.tushare_token.get_secret_value())

    @property
    def has_llm(self) -> bool:
        return bool(
            self.llm_api_key
            and self.llm_api_key.get_secret_value()
            and self.llm_base_url
            and self.llm_model
        )

    @property
    def refresh_times(self) -> list[str]:
        return [item.strip() for item in self.fixed_refresh_times.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
