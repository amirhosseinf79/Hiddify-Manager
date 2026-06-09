"""Central configuration. Non-secret seller metadata lives here;
secrets (base URL + API keys) are loaded from a .env file."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
HISTORY_FILE = DATA_DIR / "history.json"

load_dotenv(BASE_DIR / ".env")

BASE_URL = os.getenv("HIDDIFY_BASE_URL", "").rstrip("/")

# How many GB of headroom a user must have left before we flag them as
# "under-utilising" (mirrors the original `limit - usage > 500` check).
UNDERUSE_THRESHOLD_GB = 500

# HTTP timeout (seconds) for every API call.
REQUEST_TIMEOUT = 30

UNLIMITED = -1  # sentinel meaning "no limit" for a seller


@dataclass
class Seller:
    name: str
    usage_limit: float = UNLIMITED   # GB cap on the seller's panel usage
    users_limit: int = UNLIMITED     # cap on number of users
    key: str = field(default="", repr=False)  # secret, loaded from env

    @property
    def has_usage_limit(self) -> bool:
        return self.usage_limit is not None and self.usage_limit > 0


# Non-secret seller definitions. Keys are injected from the environment so
# nothing sensitive is committed to source control.
_SELLER_DEFS = [
    Seller("Owner"),
    Seller("Nima"),
    Seller("Ali"),
    Seller("Saeed"),
    Seller("Vahid", usage_limit=1000),
    Seller("Yaser", usage_limit=1516),
    Seller("Mhsa", usage_limit=500),
    Seller("Khayam", usage_limit=500),
    Seller("Mahdi", usage_limit=500),
]


def load_sellers() -> list[Seller]:
    """Return sellers with their API keys populated from the environment."""
    sellers: list[Seller] = []
    missing: list[str] = []
    for s in _SELLER_DEFS:
        env_name = f"SELLER_KEY_{s.name.upper()}"
        key = os.getenv(env_name, "")
        if not key:
            missing.append(env_name)
        sellers.append(Seller(s.name, s.usage_limit, s.users_limit, key))
    if missing:
        raise RuntimeError(
            "Missing API keys in .env: " + ", ".join(missing)
        )
    return sellers


def owner_key(sellers: list[Seller]) -> str:
    """The Owner key doubles as the global admin key (user listing)."""
    for s in sellers:
        if s.name == "Owner":
            return s.key
    raise RuntimeError("No 'Owner' seller defined")
