import logging
from logging.handlers import RotatingFileHandler

from app.utils.paths import logs_root


def setup_logging() -> None:
    logs_root().mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(logs_root() / "drivenest.log", maxBytes=2_000_000,
                                  backupCount=3, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
