"""Console and rotating-file logging with secrets masked."""
import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

MASK = "***"

_PATTERNS = [
    # key=value and "key": "value" forms
    re.compile(
        r"(?i)((?:signature|listenkey|apikey|api_key|api_secret|secret|token|x-mbx-apikey)"
        r"[\"']?\s*[=:]\s*[\"']?)[A-Za-z0-9_\-:]{8,}"
    ),
    # password inside a database connection string
    re.compile(r"(postgres(?:ql)?(?:\+\w+)?://[^:/@\s]+:)[^@\s]+(?=@)"),
    # Telegram bot tokens, including inside api.telegram.org/bot<token>/ URLs
    re.compile(r"()\d{6,12}:[A-Za-z0-9_\-]{30,}"),
]


class MaskingFormatter(logging.Formatter):
    """Masks the final text, so tracebacks are covered too."""

    def __init__(self, secrets: list[str]):
        super().__init__("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
        self._secrets = sorted((s for s in secrets if len(s) >= 6), key=len, reverse=True)

    def mask(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, MASK)
        for pattern in _PATTERNS:
            text = pattern.sub(lambda m: m.group(1) + MASK, text)
        return text

    def format(self, record: logging.LogRecord) -> str:
        return self.mask(super().format(record))


def setup_logging(log_dir: Path, secrets: list[str], level: str = "INFO") -> MaskingFormatter:
    log_dir.mkdir(parents=True, exist_ok=True)
    formatter = MaskingFormatter(secrets)

    console = logging.StreamHandler()
    file = RotatingFileHandler(log_dir / "bot.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level.upper())
    for handler in (console, file):
        handler.setFormatter(formatter)
        root.addHandler(handler)

    # These libraries print headers and signed URLs at DEBUG level.
    for noisy in ("ccxt", "aiohttp", "websockets", "httpx", "httpcore", "telegram"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    return formatter
