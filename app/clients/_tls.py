"""One TLS context per process for the outbound HTTP clients (weather, traffic).

Building a context loads the CA bundle, which takes about half a second on Windows; reusing it keeps a cache
miss (a new httpx.AsyncClient) cheap.
"""

from __future__ import annotations

import ssl
from functools import lru_cache

import certifi


@lru_cache(maxsize=1)
def tls_context() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=certifi.where())
