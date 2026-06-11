"""Central configuration.

Panel/seller definitions (admin API keys, panel base URLs, usage limits)
are loaded from ``data/sellers.json`` (gitignored — it contains secrets).
Copy ``data/sellers.example.json`` to ``data/sellers.json`` and fill in
real values to get started.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
HISTORY_FILE = DATA_DIR / "history.json"
SELLERS_FILE = DATA_DIR / "sellers.json"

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
    key: str = field(default="", repr=False)        # secret admin API key/uuid
    base_url: str = field(default="", repr=False)   # panel URL for this seller

    @property
    def has_usage_limit(self) -> bool:
        return self.usage_limit is not None and self.usage_limit > 0


def load_sellers(path: Path = SELLERS_FILE) -> list[Seller]:
    """Load panel/seller definitions from a JSON file.

    Expected format (see ``data/sellers.example.json``)::

        {
          "default_base_url": "https://panel.example.com/PROXY/api/v2/admin",
          "sellers": [
            {
              "name": "Owner",
              "key": "00000000-0000-0000-0000-000000000000",
              "base_url": "https://panel-a.example.com/PROXY/api/v2/admin",
              "usage_limit": -1,
              "users_limit": -1
            },
            {"name": "Nima", "key": "...", "usage_limit": 1000}
          ]
        }

    ``base_url`` is optional per-seller; if omitted, ``default_base_url``
    is used. ``usage_limit`` / ``users_limit`` default to -1 (unlimited)
    if omitted. Exactly one seller must be named "Owner" — its key doubles
    as the global admin key used to list all users.
    """
    if not path.exists():
        raise RuntimeError(
            f"Seller config not found: {path}\n"
            f"Copy {path.with_name('sellers.example.json').name} to "
            f"{path.name} (in the same folder) and fill in real values."
        )

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise RuntimeError(f"{path} must contain a JSON object")

    default_base_url = str(data.get("default_base_url") or "").rstrip("/")

    raw_sellers = data.get("sellers")
    if not isinstance(raw_sellers, list) or not raw_sellers:
        raise RuntimeError(f"{path} must define a non-empty 'sellers' list")

    sellers: list[Seller] = []
    errors: list[str] = []
    seen_names: set[str] = set()

    for i, entry in enumerate(raw_sellers):
        if not isinstance(entry, dict):
            errors.append(f"sellers[{i}] must be an object")
            continue

        name = str(entry.get("name", "")).strip()
        if not name:
            errors.append(f"sellers[{i}] is missing 'name'")
            continue
        if name in seen_names:
            errors.append(f"duplicate seller name '{name}'")
            continue
        seen_names.add(name)

        key = str(entry.get("key") or entry.get("uuid") or "")
        if not key:
            errors.append(f"seller '{name}' is missing 'key' (its admin API uuid)")

        base_url = str(entry.get("base_url") or default_base_url).rstrip("/")
        if not base_url:
            errors.append(
                f"seller '{name}' has no 'base_url' and no 'default_base_url' is set"
            )

        try:
            usage_limit = float(entry.get("usage_limit", UNLIMITED))
        except (TypeError, ValueError):
            errors.append(f"seller '{name}' has a non-numeric 'usage_limit'")
            usage_limit = UNLIMITED

        try:
            users_limit = int(entry.get("users_limit", UNLIMITED))
        except (TypeError, ValueError):
            errors.append(f"seller '{name}' has a non-numeric 'users_limit'")
            users_limit = UNLIMITED

        sellers.append(Seller(name, usage_limit, users_limit, key, base_url))

    if not any(s.name == "Owner" for s in sellers):
        errors.append("no seller named 'Owner' defined (required as the global admin)")

    if errors:
        raise RuntimeError(f"Errors in {path}:\n  - " + "\n  - ".join(errors))

    return sellers


def get_owner(sellers: list[Seller]) -> Seller:
    """The Owner seller doubles as the global admin (user listing)."""
    for s in sellers:
        if s.name == "Owner":
            return s
    raise RuntimeError("No 'Owner' seller defined")


def owner_key(sellers: list[Seller]) -> str:
    """The Owner key doubles as the global admin key (user listing)."""
    return get_owner(sellers).key
