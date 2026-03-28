"""Configuration loaded from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env if present (local development)
load_dotenv()


@dataclass
class Config:
    # Credentials
    previas_email: str = field(default_factory=lambda: os.environ["PREVIAS_EMAIL"])
    previas_password: str = field(default_factory=lambda: os.environ["PREVIAS_PASSWORD"])
    anthropic_api_key: str = field(default_factory=lambda: os.environ["ANTHROPIC_API_KEY"])

    # Turso DB
    turso_database_url: str = field(default_factory=lambda: os.getenv("TURSO_DATABASE_URL", ""))
    turso_auth_token: str = field(default_factory=lambda: os.getenv("TURSO_AUTH_TOKEN", ""))

    # Generation
    markets_per_day: int = field(default_factory=lambda: int(os.getenv("MARKETS_PER_DAY", "18")))
    dry_run: bool = field(default_factory=lambda: os.getenv("DRY_RUN", "false").lower() == "true")
    headless: bool = field(
        default_factory=lambda: os.getenv("HEADLESS", "true").lower() != "false"
    )

    # Claude model
    claude_model: str = field(
        default_factory=lambda: os.getenv("CLAUDE_MODEL", "claude-sonnet-4-5-20251001")
    )

    # Resolution date constraints
    min_resolution_days: int = field(
        default_factory=lambda: int(os.getenv("PREVIAS_MIN_RESOLUTION_DAYS", "30"))
    )

    @classmethod
    def from_env(cls) -> "Config":
        return cls()

    def validate(self) -> None:
        """Raise ValueError if required config is missing."""
        required = {
            "PREVIAS_EMAIL": self.previas_email,
            "PREVIAS_PASSWORD": self.previas_password,
            "ANTHROPIC_API_KEY": self.anthropic_api_key,
        }
        missing = [k for k, v in required.items() if not v]
        if missing:
            raise ValueError(f"Missing required env vars: {', '.join(missing)}")
