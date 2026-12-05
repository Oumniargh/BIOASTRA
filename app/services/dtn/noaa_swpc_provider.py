"""Small cached client for NOAA SWPC's public alerts JSON feed.

The feed is a live alert feed, not a historical contact-plan API. Do not use
these live events to reinterpret old simulation timestamps.
"""
import json
import re
import time
from urllib.request import Request, urlopen


class NoaaSwpcProvider:
    ALERTS_URL = "https://services.swpc.noaa.gov/products/alerts.json"

    def __init__(self, cache_seconds=300, timeout_seconds=5, opener=None):
        if cache_seconds < 0 or timeout_seconds <= 0:
            raise ValueError("Cache duration must be non-negative and timeout positive")
        self.cache_seconds = cache_seconds
        self.timeout_seconds = timeout_seconds
        self.opener = opener or urlopen
        self._cached_events = []
        self._last_fetch = 0.0

    @staticmethod
    def _parse_alerts(payload):
        if not isinstance(payload, list):
            raise ValueError("Unexpected NOAA alerts response")
        events = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            message = str(item.get("message", ""))
            matches = re.findall(r"\\bR([1-5])\\b", message.upper())
            if not matches:
                continue
            severity = max(matches, key=int)
            events.append({
                "severity": f"R{severity}",
                "issued": item.get("issue_datetime"),
                "product_id": item.get("product_id"),
                "message": message,
                "scope": "HF_SUNLIT_SIDE",
            })
        return events

    def get_active_blackouts(self):
        now = time.monotonic()
        if self._last_fetch and now - self._last_fetch < self.cache_seconds:
            return list(self._cached_events)

        request = Request(
            self.ALERTS_URL,
            headers={"Accept": "application/json", "User-Agent": "BIOASTRA-DTN/1.0"},
        )
        with self.opener(request, timeout=self.timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))

        self._cached_events = self._parse_alerts(payload)
        self._last_fetch = now
        return list(self._cached_events)
