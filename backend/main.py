import os

import uvicorn

from app.core.config import settings
from app.core.logging import get_uvicorn_log_config


def main() -> None:
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    log_level = os.getenv("LOG_LEVEL", "info").lower()
    log_format = os.getenv("LOG_FORMAT", "json").lower()
    log_file = settings.LOG_FILE
    reload = os.getenv("RELOAD", "").lower() in ("1", "true", "yes")

    log_config = get_uvicorn_log_config(
        level=log_level, fmt=log_format, log_file=log_file
    )

    uvicorn.run(
        "app.api.app:create_app",
        host=host,
        port=port,
        log_level=log_level,
        log_config=log_config,
        reload=reload,
        lifespan="on",
        loop="uvloop",
        factory=True,
    )


if __name__ == "__main__":
    main()
