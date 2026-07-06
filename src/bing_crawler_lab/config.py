from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BCL_", env_file=".env")

    headless: bool = False
    browser_profile_dir: str = "browser-profile"
    browser_profile_dirs: str = ""
    diagnostic_dir: str = "debug-bing-pages"

    error_cache_ttl_seconds: int = 30
    cache_ttl_seconds: int = 600
    cache_max_size: int = 256

    locale: str = "zh-CN"
    timezone_id: str = "Asia/Shanghai"
    viewport_width: int = 1440
    viewport_height: int = 900

    bing_setlang: str = "zh-CN"
    bing_cc: str = "CN"
    min_request_interval_seconds: float = 3.0
    serialize_bing_requests: bool = True
    verification_cooldown_seconds: float = 120.0

    user_agent: str = Field(
        default=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/126.0.0.0 Safari/537.36"
        )
    )


settings = Settings()