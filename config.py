import os
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse


def _parse_int_ids(raw: str) -> List[int]:
    """Parse comma-separated Telegram numeric user IDs into a deduplicated list."""
    ids: List[int] = []
    for part in str(raw or "").replace("،", ",").split(","):
        cleaned = part.strip()
        if cleaned and cleaned.lstrip("-").isdigit():
            value = int(cleaned)
            if value != 0 and value not in ids:
                ids.append(value)
    return ids


class Settings(BaseSettings):
    # Bot & Database Credentials
    BOT_TOKEN: str = Field(
        default_factory=lambda: os.getenv("BOT_TOKEN", ""),
        description="Telegram Bot Token from @BotFather",
    )
    NEON_API_KEY: str = Field(
        default_factory=lambda: os.getenv("NEON_API_KEY", ""),
        description="Optional Neon API Key for setup scripts",
    )
    DATABASE_URL: str = Field(
        default_factory=lambda: os.getenv("DATABASE_URL", ""),
        description="PostgreSQL connection string (Neon)",
    )

    # Admin Role Configuration (comma-separated lists preferred; single-ID vars kept for compatibility)
    ADMIN_IDS: str = Field(
        default_factory=lambda: os.getenv("ADMIN_IDS", ""),
        description="Comma-separated Telegram User IDs for Head/Super Admins",
    )
    LOCKER_ADMIN_IDS: str = Field(
        default_factory=lambda: os.getenv("LOCKER_ADMIN_IDS", ""),
        description="Comma-separated Telegram User IDs for Locker and Auth Sub-Admins",
    )
    ADMIN_TELEGRAM_ID: int = Field(
        default_factory=lambda: int(os.getenv("ADMIN_TELEGRAM_ID", "0") or "0"),
        description="Legacy single Head Admin Telegram User ID (optional)",
    )
    LOCKER_AUTH_ADMIN_ID: int = Field(
        default_factory=lambda: int(os.getenv("LOCKER_AUTH_ADMIN_ID", "0") or "0"),
        description="Legacy single Locker and Auth Sub-Admin Telegram User ID (optional)",
    )

    # Payment Configuration
    PAYMENT_CARD_NUMBER: str = Field(
        default_factory=lambda: os.getenv("PAYMENT_CARD_NUMBER", "0000-0000-0000-0000"),
        description="Bank card number shown to locker lottery winners",
    )
    PAYMENT_CARD_OWNER: str = Field(
        default_factory=lambda: os.getenv("PAYMENT_CARD_OWNER", "نام صاحب حساب"),
        description="Bank card holder name shown to locker lottery winners",
    )
    LOCKER_PRICE: str = Field(
        default_factory=lambda: os.getenv("LOCKER_PRICE", "۲۳۰,۰۰۰ تومان"),
        description="Display text for locker rental fee",
    )

    # Storage & Webhook Configuration
    STORAGE_CHANNEL_ID: int = Field(
        default_factory=lambda: int(os.getenv("STORAGE_CHANNEL_ID", "0") or "0"),
        description="Telegram Private Storage Channel ID (starts with -100)",
    )
    WEBHOOK_SECRET: str = Field(
        default_factory=lambda: os.getenv("WEBHOOK_SECRET", "change_me_to_a_strong_random_secret"),
        description="Secret token for Telegram webhook validation",
    )
    WEBHOOK_HOST: str = Field(
        default_factory=lambda: os.getenv("WEBHOOK_HOST", "https://your-service.onrender.com"),
        description="Public deployment host URL (e.g. Render / Vercel)",
    )
    WEBHOOK_PATH: str = Field(
        default_factory=lambda: os.getenv("WEBHOOK_PATH", "/api/webhook"),
        description="Path for Telegram webhook endpoint",
    )
    ENVIRONMENT: str = Field(
        default_factory=lambda: os.getenv("ENVIRONMENT", "production"),
        description="Environment mode: development/production",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def admin_id_list(self) -> List[int]:
        ids = _parse_int_ids(self.ADMIN_IDS)
        if self.ADMIN_TELEGRAM_ID and self.ADMIN_TELEGRAM_ID not in ids:
            ids.insert(0, self.ADMIN_TELEGRAM_ID)
        return ids

    @property
    def locker_admin_id_list(self) -> List[int]:
        ids = _parse_int_ids(self.LOCKER_ADMIN_IDS)
        if self.LOCKER_AUTH_ADMIN_ID and self.LOCKER_AUTH_ADMIN_ID not in ids:
            ids.insert(0, self.LOCKER_AUTH_ADMIN_ID)
        return ids

    @property
    def all_admin_ids(self) -> List[int]:
        ids = list(self.admin_id_list)
        for aid in self.locker_admin_id_list:
            if aid not in ids:
                ids.append(aid)
        return ids

    @property
    def primary_admin_id(self) -> int:
        return self.admin_id_list[0] if self.admin_id_list else 0

    def is_head_admin(self, user_id: int) -> bool:
        return bool(user_id) and user_id in self.admin_id_list

    def is_locker_admin(self, user_id: int) -> bool:
        return bool(user_id) and user_id in self.locker_admin_id_list and user_id not in self.admin_id_list

    def is_any_admin(self, user_id: int) -> bool:
        return bool(user_id) and user_id in self.all_admin_ids

    @property
    def async_database_url(self) -> str:
        """
        Converts postgresql:// to postgresql+asyncpg:// and formats query parameters for asyncpg.
        """
        url = self.DATABASE_URL.strip().strip('"\'')
        if not url:
            return ""

        # Normalize driver
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)

        # Parse query string for asyncpg compatibility
        parsed = urlparse(url)
        query_params = parse_qs(parsed.query)

        # asyncpg does not recognize sslmode or channel_binding parameters in the DSN
        query_params.pop("sslmode", None)
        query_params.pop("channel_binding", None)
        query_params["ssl"] = ["require"]

        clean_query = urlencode(query_params, doseq=True)
        return urlunparse((
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            clean_query,
            parsed.fragment,
        ))

    @property
    def webhook_url(self) -> str:
        base = self.WEBHOOK_HOST.rstrip("/")
        path = self.WEBHOOK_PATH.lstrip("/")
        return f"{base}/{path}"


settings = Settings()
