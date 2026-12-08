"""Small helpers shared by the ingestion jobs and the app."""

from __future__ import annotations

import logging
import os
import re
from typing import Any
from urllib.parse import urljoin, urlparse

_LOGGING_CONFIGURED = False


def get_logger(name: str) -> logging.Logger:
    """Return a module logger, configuring root logging once from LOG_LEVEL."""
    global _LOGGING_CONFIGURED
    if not _LOGGING_CONFIGURED:
        logging.basicConfig(
            level=os.getenv("LOG_LEVEL", "INFO").upper(),
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
        _LOGGING_CONFIGURED = True
    return logging.getLogger(name)


def as_dict(value: Any) -> dict[str, Any]:
    """Normalise SDK response objects (dict, pydantic, plain object) to a dict."""
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if hasattr(value, "__dict__"):
        return vars(value)
    return {}


def https_url(value: Any, base_url: str = "") -> str:
    """Resolve ``value`` against ``base_url`` and return it as an https URL, or ''."""
    if not value:
        return ""
    resolved = urljoin(base_url, str(value).strip())
    if resolved.startswith("http://"):
        resolved = "https://" + resolved[len("http://"):]
    parsed = urlparse(resolved)
    return resolved if parsed.scheme == "https" and parsed.netloc else ""


def slugify(value: str, fallback: str = "brand") -> str:
    slug = re.sub(r"[^0-9a-z]+", "-", value.lower()).strip("-")
    return slug or fallback
