"""HTTP access to the Hiddify admin API, with parallel fetching."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

import config
from config import Seller


class HiddifyClient:
    """Thin wrapper around the Hiddify admin REST API.

    A single ``requests.Session`` is reused for connection pooling, and
    per-seller status calls are issued concurrently from a thread pool.
    """

    def __init__(self, base_url: str = config.BASE_URL,
                 timeout: int = config.REQUEST_TIMEOUT,
                 max_workers: int = 8):
        if not base_url:
            raise RuntimeError("HIDDIFY_BASE_URL is not set (check your .env)")
        self.base_url = base_url
        self.timeout = timeout
        self.max_workers = max_workers
        self._session = requests.Session()

    def _headers(self, api_key: str) -> dict:
        return {"Accept": "application/json", "Hiddify-API-Key": api_key}

    def _get(self, path: str, api_key: str) -> dict | list:
        resp = self._session.get(
            f"{self.base_url}{path}",
            headers=self._headers(api_key),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    # ---- public endpoints -------------------------------------------------

    def get_users(self, api_key: str) -> list[dict]:
        """All users visible to the given (owner) admin key."""
        return self._get("/user/", api_key)

    def get_server_status(self, api_key: str) -> dict:
        """Raw server_status payload for one seller key."""
        return self._get("/server_status", api_key)

    def get_all_server_status(self, sellers: list[Seller]) -> dict[str, dict]:
        """Fetch ``server_status`` for every seller concurrently.

        Returns a mapping of seller name -> payload. Failures are captured
        per-seller (stored under an ``_error`` key) so one bad panel does not
        abort the whole report.
        """
        results: dict[str, dict] = {}

        def _task(seller: Seller) -> tuple[str, dict]:
            try:
                return seller.name, self.get_server_status(seller.key)
            except requests.RequestException as exc:  # network/HTTP error
                return seller.name, {"_error": str(exc)}

        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            futures = [pool.submit(_task, s) for s in sellers]
            for fut in as_completed(futures):
                name, payload = fut.result()
                results[name] = payload
        return results

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "HiddifyClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
