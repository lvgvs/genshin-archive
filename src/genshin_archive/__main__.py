"""`python -m genshin_archive` / `genshin-archive`: run the server."""

from __future__ import annotations

import logging
import os

import uvicorn


def main() -> None:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(
        "genshin_archive.app:get_app",
        factory=True,
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8080")),
        proxy_headers=True,
        forwarded_allow_ips=os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1"),
    )


if __name__ == "__main__":
    main()
