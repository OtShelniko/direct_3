from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import time
from typing import Any, Iterable
from urllib import error, parse, request


class WebmasterClientError(RuntimeError):
    """Base integration error for Yandex Webmaster client."""


class WebmasterRateLimitError(WebmasterClientError):
    """Raised on HTTP 429 or throttling responses."""


@dataclass
class QueryMetric:
    query: str
    clicks: int
    ctr: float


class WebmasterClient:
    """Yandex Webmaster search query metrics client with optional demo mode."""

    def __init__(
        self,
        oauth_token: str,
        user_login: str,
        api_url: str,
        host_id: str,
        user_id: str,
        timeout_sec: float,
        retry_attempts: int,
        retry_base_delay_sec: float,
        demo_mode: bool = False,
        logger: logging.Logger | None = None,
    ) -> None:
        self.oauth_token = oauth_token
        self.user_login = user_login
        self.api_url = api_url.rstrip("/")
        self.host_id = host_id
        self.user_id = user_id
        self.timeout_sec = timeout_sec
        self.retry_attempts = retry_attempts
        self.retry_base_delay_sec = retry_base_delay_sec
        self.demo_mode = demo_mode
        self.logger = logger or logging.getLogger(__name__)

    def collect(self, seeds: Iterable[str], limit: int = 100, page_size: int = 50) -> list[QueryMetric]:
        if self.demo_mode:
            self.logger.warning("NON-PRODUCTION: Webmaster demo mode is enabled.")
            return self._collect_demo(seeds)

        user_id = self.user_id or self._resolve_user_id()
        if not user_id:
            raise WebmasterClientError("Unable to resolve webmaster user_id from API.")

        offset = 0
        rows: list[QueryMetric] = []
        while len(rows) < limit:
            batch = min(page_size, limit - len(rows))
            query = parse.urlencode({"offset": offset, "limit": batch})
            path = f"user/{user_id}/hosts/{parse.quote(self.host_id, safe='')}/search-queries/popular/?{query}"
            data = self._get_json(path)
            items = self._extract_items(data)
            if not items:
                break
            rows.extend(items)
            offset += batch

        if not rows:
            raise WebmasterClientError(
                "Webmaster client returned 0 query rows. Verify host_id permissions and API availability."
            )

        # Seed filter (basic): leave only rows containing any seed term for relevance
        normalized_seeds = [s.strip().lower() for s in seeds if s.strip()]
        if normalized_seeds:
            filtered = [
                row
                for row in rows
                if any(seed in row.query.lower() or row.query.lower() in seed for seed in normalized_seeds)
            ]
            if filtered:
                return filtered
        return rows

    def _resolve_user_id(self) -> str:
        data = self._get_json("user/")
        if isinstance(data, dict):
            for key in ("user_id", "id", "userId"):
                if key in data:
                    return str(data[key])
        return ""

    def _get_json(self, path: str) -> dict[str, Any]:
        url = f"{self.api_url}/{path.lstrip('/')}"
        headers = {
            "Authorization": f"OAuth {self.oauth_token}",
            "User-Login": self.user_login,
            "Accept": "application/json",
        }

        for attempt in range(1, self.retry_attempts + 1):
            req = request.Request(url=url, headers=headers, method="GET")
            try:
                with request.urlopen(req, timeout=self.timeout_sec) as resp:
                    raw = resp.read().decode("utf-8")
                    parsed = json.loads(raw)
                    return parsed
            except error.HTTPError as exc:
                status = getattr(exc, "code", 0)
                details = exc.read().decode("utf-8", errors="ignore") if hasattr(exc, "read") else ""
                if status == 429:
                    if attempt < self.retry_attempts:
                        self._sleep_backoff(attempt)
                        continue
                    raise WebmasterRateLimitError(
                        f"Webmaster rate limit exceeded (HTTP 429). url={url}. details={details[:500]}"
                    ) from exc
                if status >= 500 and attempt < self.retry_attempts:
                    self._sleep_backoff(attempt)
                    continue
                raise WebmasterClientError(
                    f"Webmaster HTTP error status={status} url={url}. details={details[:500]}"
                ) from exc
            except error.URLError as exc:
                if attempt < self.retry_attempts:
                    self._sleep_backoff(attempt)
                    continue
                raise WebmasterClientError(f"Webmaster network error url={url}: {exc}") from exc
            except TimeoutError as exc:
                if attempt < self.retry_attempts:
                    self._sleep_backoff(attempt)
                    continue
                raise WebmasterClientError(f"Webmaster timeout url={url}: {exc}") from exc
            except json.JSONDecodeError as exc:
                raise WebmasterClientError(f"Webmaster returned non-JSON response from {url}") from exc

        raise WebmasterClientError("Webmaster request failed after retries")

    def _extract_items(self, data: dict[str, Any]) -> list[QueryMetric]:
        if not isinstance(data, dict):
            return []

        source = []
        for key in ("queries", "items", "rows"):
            val = data.get(key)
            if isinstance(val, list):
                source = val
                break
        if not source and isinstance(data.get("result"), dict):
            result = data["result"]
            for key in ("queries", "items", "rows"):
                val = result.get(key)
                if isinstance(val, list):
                    source = val
                    break

        out: list[QueryMetric] = []
        for item in source:
            if not isinstance(item, dict):
                continue
            query_text = str(item.get("query") or item.get("text") or item.get("phrase") or "").strip()
            clicks_raw = item.get("clicks", 0)
            ctr_raw = item.get("ctr", 0)
            try:
                clicks = int(float(clicks_raw))
            except (TypeError, ValueError):
                clicks = 0
            try:
                ctr = float(ctr_raw)
            except (TypeError, ValueError):
                ctr = 0.0
            if ctr > 1.0:
                ctr = ctr / 100.0
            if query_text:
                out.append(QueryMetric(query=query_text, clicks=max(0, clicks), ctr=max(0.0, ctr)))
        return out

    def _sleep_backoff(self, attempt: int) -> None:
        delay = self.retry_base_delay_sec * (2 ** (attempt - 1))
        self.logger.warning("Webmaster retry attempt=%s delay_sec=%.2f", attempt, delay)
        time.sleep(delay)

    @staticmethod
    def _collect_demo(seeds: Iterable[str]) -> list[QueryMetric]:
        result: list[QueryMetric] = []
        for seed in seeds:
            q = seed.strip()
            if not q:
                continue
            result.append(QueryMetric(query=q, clicks=max(1, len(q) // 2), ctr=0.05))
        return result
