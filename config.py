"""Central configuration.

Panel/seller definitions (panel base URLs, admin API keys, usage limits)
are loaded from ``data/sellers.json`` (gitignored — it contains secrets).
Copy ``data/sellers.example.json`` to ``data/sellers.json`` and fill in
real values to get started.

Each *panel* is an independent Hiddify instance with its own base URL and
its own admin/"Owner" key (used to list every user on that panel). A panel
can have any number of sellers, each with their own API key and optional
usage/user limits.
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
    panel: str = field(default="", repr=False)      # name of the owning panel
    is_owner: bool = field(default=False, repr=False)  # panel admin/global key

    @property
    def has_usage_limit(self) -> bool:
        return self.usage_limit is not None and self.usage_limit > 0


@dataclass
class Panel:
    name: str
    base_url: str = field(repr=False)
    sellers: list[Seller] = field(default_factory=list)
    owner: Seller | None = field(default=None, repr=False)


def load_panels(path: Path = SELLERS_FILE) -> list[Panel]:
    """Load panel/seller definitions from a JSON file.

    Expected format (see ``data/sellers.example.json``)::

        {
          "panels": [
            {
              "name": "Panel-DE",
              "base_url": "https://panel-a.example.com/PROXY/api/v2/admin",
              "owner": "Owner",
              "sellers": [
                {"name": "Owner", "key": "...", "usage_limit": -1, "users_limit": -1},
                {"name": "Nima-DE", "key": "...", "usage_limit": 1000}
              ]
            },
            {
              "name": "Panel-US",
              "base_url": "https://panel-b.example.com/PROXY/api/v2/admin",
              "owner": "Owner-US",
              "sellers": [
                {"name": "Owner-US", "key": "...", "usage_limit": -1, "users_limit": -1},
                {"name": "Nima-US", "key": "...", "usage_limit": 1000}
              ]
            }
          ]
        }

    Each panel must define a ``base_url`` and an ``owner`` field naming one
    of its ``sellers`` — that seller's key is used as the global admin key
    for listing every user on that panel. A seller may set its own
    ``base_url`` to override the panel's (rare; e.g. a reseller account on
    a different host), but normally all sellers share the panel's URL.
    Seller names must be unique across *all* panels. ``usage_limit`` /
    ``users_limit`` default to -1 (unlimited) if omitted.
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

    raw_panels = data.get("panels")
    if not isinstance(raw_panels, list) or not raw_panels:
        raise RuntimeError(f"{path} must define a non-empty 'panels' list")

    panels: list[Panel] = []
    errors: list[str] = []
    seen_panel_names: set[str] = set()
    seen_seller_names: set[str] = set()

    for pi, pentry in enumerate(raw_panels):
        if not isinstance(pentry, dict):
            errors.append(f"panels[{pi}] must be an object")
            continue

        panel_name = str(pentry.get("name", "")).strip() or f"panel-{pi + 1}"
        if panel_name in seen_panel_names:
            errors.append(f"duplicate panel name '{panel_name}'")
        seen_panel_names.add(panel_name)

        panel_base_url = str(pentry.get("base_url") or "").rstrip("/")
        if not panel_base_url:
            errors.append(f"panel '{panel_name}' is missing 'base_url'")

        owner_name = str(pentry.get("owner", "")).strip()
        if not owner_name:
            errors.append(
                f"panel '{panel_name}' is missing 'owner' "
                f"(name of the seller whose key is the panel admin key)"
            )

        raw_sellers = pentry.get("sellers")
        if not isinstance(raw_sellers, list) or not raw_sellers:
            errors.append(f"panel '{panel_name}' must define a non-empty 'sellers' list")
            raw_sellers = []

        sellers: list[Seller] = []
        for si, entry in enumerate(raw_sellers):
            if not isinstance(entry, dict):
                errors.append(f"panel '{panel_name}' sellers[{si}] must be an object")
                continue

            name = str(entry.get("name", "")).strip()
            if not name:
                errors.append(f"panel '{panel_name}' sellers[{si}] is missing 'name'")
                continue
            if name in seen_seller_names:
                errors.append(f"duplicate seller name '{name}'")
                continue
            seen_seller_names.add(name)

            key = str(entry.get("key") or entry.get("uuid") or "")
            if not key:
                errors.append(f"seller '{name}' is missing 'key' (its admin API uuid)")

            base_url = str(entry.get("base_url") or panel_base_url).rstrip("/")
            if not base_url:
                errors.append(
                    f"seller '{name}' has no 'base_url' and panel "
                    f"'{panel_name}' has no 'base_url' either"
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

            sellers.append(Seller(
                name, usage_limit, users_limit, key, base_url,
                panel=panel_name, is_owner=(name == owner_name),
            ))

        owner = next((s for s in sellers if s.is_owner), None)
        if owner_name and owner is None:
            errors.append(
                f"panel '{panel_name}' owner '{owner_name}' does not match "
                f"any seller name in its 'sellers' list"
            )

        panels.append(Panel(panel_name, panel_base_url, sellers, owner))

    if errors:
        raise RuntimeError(f"Errors in {path}:\n  - " + "\n  - ".join(errors))

    return panels


def all_sellers(panels: list[Panel]) -> list[Seller]:
    """Flatten every seller across all panels into a single list."""
    return [s for p in panels for s in p.sellers]


def all_owners(panels: list[Panel]) -> list[Seller]:
    """Every panel's admin/"Owner" seller, one per panel."""
    return [p.owner for p in panels if p.owner is not None]
