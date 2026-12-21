"""Requêtes HTTP (bibliothèque standard, certificats de certifi)."""

import json
import ssl
import time
import urllib.request
from typing import Any

USER_AGENT = "cb-watch/0.1"


def ssl_context() -> ssl.SSLContext:
    """Contexte TLS avec les certificats de certifi s'il est installé."""
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def get(url: str, headers: dict[str, str] | None = None, attempts: int = 3) -> bytes:
    """GET avec quelques nouvelles tentatives (les API publiques sont parfois lentes)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=30, context=ssl_context()) as response:
                data: bytes = response.read()
                return data
        except OSError:
            if attempt == attempts - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    raise AssertionError("unreachable")


def post_json(url: str, payload: dict[str, Any]) -> int:
    """POST d'un corps JSON ; renvoie le code HTTP."""
    body = json.dumps(payload).encode()
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30, context=ssl_context()) as response:
        status: int = response.status
        return status
