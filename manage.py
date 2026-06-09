import requests
import math

BASE_URL = "https://pnl1.smart-acc.ir/KieEz7nIrpYvh/api/v2/admin"
API_KEY = "829fe233-4fc9-4294-bb96-ceb34330b126"

sellers = [
    {"name": "Owner", "key": "829fe233-4fc9-4294-bb96-ceb34330b126", "total_usage": 0, "total_limit": 0, "active_users": 0, "seller_limits": {"usage": -1, "users": -1}},
    {"name": "Nima", "key": "de773200-ebba-494c-a859-7d5cc638cd48", "total_usage": 0, "total_limit": 0, "active_users": 0, "seller_limits": {"usage": -1, "users": -1}},
    {"name": "Ali", "key": "467ec938-89d5-44b8-9f22-1424e4f40213", "total_usage": 0, "total_limit": 0, "active_users": 0, "seller_limits": {"usage": -1, "users": -1}},
    {"name": "Saeed", "key": "80b033e4-86d4-4b8a-aad7-769f8dc5d058", "total_usage": 0, "total_limit": 0, "active_users": 0, "seller_limits": {"usage": -1, "users": -1}},
    {"name": "Vahid", "key": "99ddb1d9-e512-477b-a6db-453f752c3f91", "total_usage": 0, "total_limit": 0, "active_users": 0, "seller_limits": {"usage": 1000, "users": -1}},
    {"name": "Yaser", "key": "ee89fe86-9f98-4978-a62e-37cf75913bee", "total_usage": 0, "total_limit": 0, "active_users": 0, "seller_limits": {"usage": 1516, "users": -1}},
    {"name": "Mhsa", "key": "5372a555-81d2-4cc1-b50b-7b32ddf70090", "total_usage": 0, "total_limit": 0, "active_users": 0, "seller_limits": {"usage": 500, "users": -1}},
    {"name": "Khayam", "key": "01554319-0da9-4bd8-9f9b-b675910a5a7b", "total_usage": 0, "total_limit": 0, "active_users": 0, "seller_limits": {"usage": 500, "users": -1}},
    {"name": "Mahdi", "key": "41ce99ed-80ea-4b2c-8bbd-dd552ab5d8d1", "total_usage": 0, "total_limit": 0, "active_users": 0, "seller_limits": {"usage": 500, "users": -1}},
]

headers = {
    "Accept": "application/json",
    "Hiddify-API-Key": API_KEY,
}


def to_float(value, default=0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def bytes_to_gb(value):
    return to_float(value) / (1024 ** 3)


def usage_percent(usage, limit):
    return (usage / limit * 100) if limit > 0 else 0


def get_server_stats(admin_stats):
    system = admin_stats.get("stats", {}).get("system", {})
    usage_history = admin_stats.get("usage_history", {})

    today_usage_gb = bytes_to_gb(usage_history.get("today", {}).get("usage"))
    yesterday_usage_gb = bytes_to_gb(usage_history.get("yesterday", {}).get("usage"))
    monthly_usage_gb = bytes_to_gb(usage_history.get("last_30_days", {}).get("usage"))
    total_usage = bytes_to_gb(usage_history.get("total", {}).get("usage"))

    return {
        "online_now": int(to_float(usage_history.get("m5", {}).get("online"))),
        "online_24h": int(to_float(usage_history.get("h24", {}).get("online"))),
        "today_usage_gb": today_usage_gb,
        "yesterday_usage_gb": yesterday_usage_gb,
        "monthly_usage_gb": monthly_usage_gb,
        "total_usage_gb": total_usage,
        "cpu_percent": to_float(system.get("cpu_percent")),
        "ram_used_gb": to_float(system.get("ram_used")),
        "ram_total_gb": to_float(system.get("ram_total")),
        "disk_used_gb": to_float(system.get("disk_used")),
        "disk_total_gb": to_float(system.get("disk_total")),
        "total_connections": int(to_float(system.get("total_connections"))),
        "total_unique_ips": int(to_float(system.get("total_unique_ips"))),
    }


users_response = requests.get(BASE_URL + "/user/", headers=headers)
users_response.raise_for_status()

users = users_response.json()
active_users = 0

for user in users:
    usage = float(user.get("current_usage_GB", 0))
    limit = float(user.get("usage_limit_GB", 0))
    if limit - usage > 500:
            print(f"{user.get('name')}, {usage:.2f}/{limit:.2f} GB")

    for seller in sellers:
        added_by = user.get("added_by_uuid", "")
        if user.get("is_active") and seller["key"] == added_by:
            seller["total_usage"] += usage
            seller["total_limit"] += limit
            seller["active_users"] += 1

    if user.get("is_active"):
        active_users += 1

print("\n-----------------------")
print(f"Total users: {len(users)}")
print(f"Active users: {active_users}")
print("-----------------------\n")

all_total_usage = 0
all_total_limit = 0
all_total_remaining = 0

for seller in sellers:
    headers = {
        "Accept": "application/json",
        "Hiddify-API-Key": seller["key"],
    }
    admin_stats_response = requests.get(BASE_URL + "/server_status", headers=headers)
    admin_stats_response.raise_for_status()
    admin_stats = admin_stats_response.json()
    server_stats = get_server_stats(admin_stats)

    total_usage = seller['total_usage']
    total_limit = seller['total_limit']
    total_remaining = total_limit - total_usage

    all_total_usage += total_usage
    all_total_limit += total_limit
    all_total_remaining += total_remaining


    seller_usage_limit = seller['seller_limits']['usage']
    panel_total_usage = server_stats['total_usage_gb']

    limit_reached = "[🔴Limit Reached]" if panel_total_usage > seller_usage_limit and seller_usage_limit > 0 else ""
    seller_usage_limit = seller_usage_limit if seller_usage_limit > 0 else math.inf

    print(f"Seller: {seller['name']} | ({seller['active_users']} users) {limit_reached}")
    print(f"Seller Usage: {panel_total_usage:.2f} / {seller_usage_limit:.2f} GB")
    print(f"Users usage: {total_usage:.2f} / {seller_usage_limit:.2f} GB | ({total_remaining:.2f} GB left)")
    # print(f"Users Usage percent: {usage_percent(total_usage, seller_usage_limit):.2f}%")
    # print(f"Today usage: {server_stats['today_usage_gb']:.2f} GB")
    # print(f"Yesterday usage: {server_stats['yesterday_usage_gb']:.2f} GB")
    # print(f"Last 30 days usage: {server_stats['monthly_usage_gb']:.2f} GB")

    if seller['name'] == "Owner":
        print()
        print(f"Online now/24h: {server_stats['online_now']} / {server_stats['online_24h']}")
        print(f"CPU: {server_stats['cpu_percent']:.2f}%")
        print(f"RAM: {server_stats['ram_used_gb']:.2f} / {server_stats['ram_total_gb']:.2f} GB")
        print(f"Disk: {server_stats['disk_used_gb']:.2f} / {server_stats['disk_total_gb']:.2f} GB")
        print(f"Connections / unique IPs: {server_stats['total_connections']} / {server_stats['total_unique_ips']}")
    
    print("------------------------\n")

print()
print(f"All Total usage: {all_total_usage:.2f} GB")
print(f"All Total quota: {all_total_limit:.2f} GB")
print(f"All total Remaining quota: {all_total_remaining:.2f} GB")
