"""Runtime settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import __version__

MIN_AUTO_REFRESH = 10


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    legacy_mcp_env: bool = False  # MCP_TOKEN is still set from an older setup; it is ignored now
    web_user: str = "admin"
    web_password: str | None = None
    user_agent: str = f"genshin-archive/{__version__}"
    meta_max_age_hours: int = 24
    enka_base: str = "https://enka.network"
    enka_store: str = "https://raw.githubusercontent.com/EnkaNetwork/API-docs/master/store"
    yatta_base: str = "https://gi.yatta.moe"
    auto_refresh_minutes: int = 60
    go_consts: str = "https://raw.githubusercontent.com/frzyc/genshin-optimizer/master/libs/gi/consts/src"
    # Desktop app: the server listens on the network for /mcp, but the web interface answers only this computer.
    web_local_only: bool = False

    @property
    def db_path(self) -> Path:
        return self.data_dir / "archive.db"

    @property
    def meta_dir(self) -> Path:
        return self.data_dir / "meta"

    @property
    def image_dir(self) -> Path:
        return self.data_dir / "images"


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def load_settings() -> Settings:
    default_dir = "/data" if Path("/data").is_dir() else "./data"
    ua = _blank_to_none(os.environ.get("ENKA_USER_AGENT"))
    return Settings(
        data_dir=Path(os.environ.get("DATA_DIR", default_dir)).resolve(),
        legacy_mcp_env=bool(_blank_to_none(os.environ.get("MCP_TOKEN"))),
        web_user=_blank_to_none(os.environ.get("WEB_USER")) or "admin",
        web_password=_blank_to_none(os.environ.get("WEB_PASSWORD")),
        user_agent=ua or f"genshin-archive/{__version__}",
        meta_max_age_hours=int(os.environ.get("META_MAX_AGE_HOURS", "24")),
        auto_refresh_minutes=max(MIN_AUTO_REFRESH, int(os.environ.get("AUTO_REFRESH_MINUTES", "60"))),
    )
