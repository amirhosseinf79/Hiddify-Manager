"""Pure computation: turn raw API payloads into structured stats.

No network or I/O here so the logic stays unit-testable.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import config
from config import Seller


def to_float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def bytes_to_gb(value) -> float:
    return to_float(value) / (1024 ** 3)


def usage_percent(usage: float, limit: float) -> float:
    return (usage / limit * 100) if limit and limit > 0 else 0.0


@dataclass
class ServerStats:
    online_now: int = 0
    online_24h: int = 0
    today_usage_gb: float = 0.0
    yesterday_usage_gb: float = 0.0
    monthly_usage_gb: float = 0.0
    total_usage_gb: float = 0.0
    cpu_percent: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    disk_used_gb: float = 0.0
    disk_total_gb: float = 0.0
    total_connections: int = 0
    total_unique_ips: int = 0


def parse_server_stats(admin_stats: dict) -> ServerStats:
    """Extract :class:`ServerStats` from a raw ``server_status`` payload."""
    system = admin_stats.get("stats", {}).get("system", {})
    history = admin_stats.get("usage_history", {})

    return ServerStats(
        online_now=int(to_float(history.get("m5", {}).get("online"))),
        online_24h=int(to_float(history.get("h24", {}).get("online"))),
        today_usage_gb=bytes_to_gb(history.get("today", {}).get("usage")),
        yesterday_usage_gb=bytes_to_gb(history.get("yesterday", {}).get("usage")),
        monthly_usage_gb=bytes_to_gb(history.get("last_30_days", {}).get("usage")),
        total_usage_gb=bytes_to_gb(history.get("total", {}).get("usage")),
        cpu_percent=to_float(system.get("cpu_percent")),
        ram_used_gb=to_float(system.get("ram_used")),
        ram_total_gb=to_float(system.get("ram_total")),
        disk_used_gb=to_float(system.get("disk_used")),
        disk_total_gb=to_float(system.get("disk_total")),
        total_connections=int(to_float(system.get("total_connections"))),
        total_unique_ips=int(to_float(system.get("total_unique_ips"))),
    )


@dataclass
class UserUsage:
    name: str
    usage: float
    limit: float
    is_active: bool = True

    @property
    def remaining(self) -> float:
        return self.limit - self.usage

    @property
    def usage_pct(self) -> float:
        return usage_percent(self.usage, self.limit)


@dataclass
class SellerStats:
    name: str
    usage_limit: float
    active_users: int = 0
    total_usage: float = 0.0   # sum of users' current usage (GB)
    total_limit: float = 0.0   # sum of users' usage_limit (GB)
    panel_total_usage: float = 0.0  # from server_status
    server: ServerStats = field(default_factory=ServerStats)
    users: list["UserUsage"] = field(default_factory=list)  # active users
    error: str | None = None
    panel: str = ""           # name of the panel this seller belongs to
    is_owner: bool = False    # this seller's key is its panel's admin key

    @property
    def total_remaining(self) -> float:
        return self.total_limit - self.total_usage

    @property
    def limit_reached(self) -> bool:
        return (self.usage_limit and self.usage_limit > 0
                and self.panel_total_usage > self.usage_limit)

    @property
    def usage_limit_display(self) -> float:
        return self.usage_limit if (self.usage_limit and self.usage_limit > 0) else math.inf


@dataclass
class UnderusedUser:
    name: str
    usage: float
    limit: float


@dataclass
class Report:
    sellers: list[SellerStats]
    total_users: int
    active_users: int
    underused_users: list[UnderusedUser]

    @property
    def all_total_usage(self) -> float:
        return sum(s.total_usage for s in self.sellers)

    @property
    def all_total_limit(self) -> float:
        return sum(s.total_limit for s in self.sellers)

    @property
    def all_total_remaining(self) -> float:
        return sum(s.total_remaining for s in self.sellers)

    def owner_server(self) -> ServerStats:
        """Server stats for the primary panel's admin (first ``is_owner``)."""
        for s in self.sellers:
            if s.is_owner:
                return s.server
        return ServerStats()

    def owners(self) -> list["SellerStats"]:
        """All panel-admin sellers, one per panel, in panel order."""
        return [s for s in self.sellers if s.is_owner]


def build_report(users: list[dict], sellers: list[Seller],
                 status_by_seller: dict[str, dict]) -> Report:
    """Aggregate users + per-seller server status into a :class:`Report`."""
    key_to_stats: dict[str, SellerStats] = {}
    seller_stats: list[SellerStats] = []
    for s in sellers:
        ss = SellerStats(name=s.name, usage_limit=s.usage_limit,
                          panel=s.panel, is_owner=s.is_owner)
        seller_stats.append(ss)
        key_to_stats[s.key] = ss

    active_users = 0
    underused: list[UnderusedUser] = []

    for user in users:
        usage = to_float(user.get("current_usage_GB", 0))
        limit = to_float(user.get("usage_limit_GB", 0))
        is_active = bool(user.get("is_active"))

        if limit - usage > config.UNDERUSE_THRESHOLD_GB:
            underused.append(UnderusedUser(user.get("name", "?"), usage, limit))

        if is_active:
            active_users += 1
            ss = key_to_stats.get(user.get("added_by_uuid", ""))
            if ss is not None:
                ss.total_usage += usage
                ss.total_limit += limit
                ss.active_users += 1
                ss.users.append(
                    UserUsage(user.get("name", "?"), usage, limit, True))

    # Attach per-seller server status (parsed).
    for s in sellers:
        ss = key_to_stats[s.key]
        payload = status_by_seller.get(s.name, {})
        if "_error" in payload:
            ss.error = payload["_error"]
            continue
        ss.server = parse_server_stats(payload)
        ss.panel_total_usage = ss.server.total_usage_gb

    return Report(
        sellers=seller_stats,
        total_users=len(users),
        active_users=active_users,
        underused_users=underused,
    )
