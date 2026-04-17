from __future__ import annotations

from dataclasses import dataclass
import os


class ConfigError(ValueError):
    """Raised when required configuration is missing or invalid."""


@dataclass
class Settings:
    # Common
    model_state_path: str = os.getenv("MODEL_STATE_PATH", "data/model_state.json")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    # Mode flags
    custom_wordstat_only: bool = os.getenv("CUSTOM_WORDSTAT_ONLY", "true").lower() in {"1", "true", "yes"}
    allow_demo_mode: bool = os.getenv("ALLOW_DEMO_MODE", "false").lower() in {"1", "true", "yes"}

    # Custom Wordstat provider (MVP primary)
    wordstat_endpoint: str = os.getenv("WORDSTAT_ENDPOINT", "")
    wordstat_folder_id: str = os.getenv("WORDSTAT_FOLDER_ID", "")
    yandex_api_key: str = os.getenv("YANDEX_API_KEY", "")
    wordstat_timeout_sec: float = float(os.getenv("WORDSTAT_TIMEOUT_SEC", "20"))
    wordstat_request_mode: str = os.getenv("WORDSTAT_REQUEST_MODE", "simple")
    wordstat_request_template_json: str = os.getenv("WORDSTAT_REQUEST_TEMPLATE_JSON", "")
    wordstat_response_items_path: str = os.getenv("WORDSTAT_RESPONSE_ITEMS_PATH", "result.items")

    # Optional legacy/extended integrations (not mandatory in custom-only mode)
    oauth_token: str = os.getenv("YANDEX_OAUTH_TOKEN", "")
    user_login: str = os.getenv("YANDEX_USER_LOGIN", "")
    webmaster_api_url: str = os.getenv("YANDEX_WEBMASTER_API_URL", "https://api.webmaster.yandex.net/v4")
    webmaster_host_id: str = os.getenv("YANDEX_WEBMASTER_HOST_ID", "")
    webmaster_user_id: str = os.getenv("YANDEX_WEBMASTER_USER_ID", "")
    webmaster_timeout_sec: float = float(os.getenv("YANDEX_WEBMASTER_TIMEOUT_SEC", "20"))

    # HTTP resilience
    retry_attempts: int = int(os.getenv("YANDEX_HTTP_RETRY_ATTEMPTS", "4"))
    retry_base_delay_sec: float = float(os.getenv("YANDEX_HTTP_RETRY_BASE_DELAY_SEC", "1.0"))

    def validate_for_run(self, demo_mode: bool = False, custom_wordstat_only: bool | None = None) -> None:
        mode_custom_only = self.custom_wordstat_only if custom_wordstat_only is None else custom_wordstat_only

        if demo_mode:
            if not self.allow_demo_mode:
                raise ConfigError(
                    "Demo mode is disabled. Set ALLOW_DEMO_MODE=true and pass --demo-mode intentionally."
                )
            return

        missing: list[str] = []
        if mode_custom_only:
            if not self.wordstat_endpoint:
                missing.append("WORDSTAT_ENDPOINT")
            if not self.wordstat_folder_id:
                missing.append("WORDSTAT_FOLDER_ID")
            if not self.yandex_api_key:
                missing.append("YANDEX_API_KEY")
        else:
            if not self.oauth_token:
                missing.append("YANDEX_OAUTH_TOKEN")
            if not self.user_login:
                missing.append("YANDEX_USER_LOGIN")

        if missing:
            raise ConfigError(
                "Missing required environment variables for current run mode: " + ", ".join(missing)
            )

        if self.retry_attempts < 1:
            raise ConfigError("YANDEX_HTTP_RETRY_ATTEMPTS must be >= 1")
        if self.wordstat_timeout_sec <= 0:
            raise ConfigError("WORDSTAT_TIMEOUT_SEC must be > 0")
        if self.webmaster_timeout_sec <= 0:
            raise ConfigError("YANDEX_WEBMASTER_TIMEOUT_SEC must be > 0")

    def webmaster_enabled(self, custom_wordstat_only: bool | None = None) -> bool:
        mode_custom_only = self.custom_wordstat_only if custom_wordstat_only is None else custom_wordstat_only
        if mode_custom_only:
            return False
        return bool(self.oauth_token and self.user_login and self.webmaster_host_id)


settings = Settings()
