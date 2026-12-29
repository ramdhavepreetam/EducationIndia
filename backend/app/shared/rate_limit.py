"""Shared SlowAPI rate limiter instance (avoids router ↔ main circular imports)."""

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
