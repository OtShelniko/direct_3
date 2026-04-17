from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import time
from typing import Any, Iterable
from urllib import error, request


class WordstatClientError(RuntimeError):
    """Base integration error for custom Wordstat provider."""


class WordstatRateLimitError(WordstatClientError):
    """Raised on HTTP 429 or API-level throttling."""


@dataclass
class WordstatKeyword:
    phrase: str
    impressions: int


class WordstatClient:
    """Custom endpoint Wordstat provider (MVP) with optional demo mode."""

    def __init__(
        self,
        endpoint: str,
        folder_id: str,
        api_key: str,
        timeout_sec: float,
        retry_attempts: int,
        retry_base_delay_sec: float,
        request_mode: str = "simple",
        request_template_json: str = "",
        response_items_path: str = "result.items",
        demo_mode: bool = False,
        logger: logging.Logger | None = None,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.folder_id = folder_id
        self.api_key = api_key
        self.timeout_sec = timeout_sec
        self.retry_attempts = retry_attempts
        self.retry_base_delay_sec = retry_base_delay_sec
        self.request_mode = request_mode
        self.request_template_json = request_template_json
        self.response_items_path = response_items_path
        self.demo_mode = demo_mode
        self.logger = logger or logging.getLogger(__name__)
        self.last_raw_responses: list[dict[str, Any]] = []

    def collect(self, seeds: Iterable[str]) -> list[WordstatKeyword]:
        if self.demo_mode:
            self.logger.warning("NON-PRODUCTION: Wordstat demo mode is enabled.")
            self.last_raw_responses = [{"demo": True, "message": "synthetic wordstat response"}]
            return self._collect_demo(seeds)

        out: list[WordstatKeyword] = []
        raw: list[dict[str, Any]] = []

        for seed in seeds:
            keyword = seed.strip()
            if not keyword:
                continue

            payload = self._build_request_payload(keyword)
            parsed = self._post_json(payload)
            raw.append(parsed)
            out.extend(self._extract_keywords(parsed))

        self.last_raw_responses = raw

        if not out:
            raise WordstatClientError(
                "Wordstat provider returned 0 keywords. Check endpoint schema, API key, folder_id and mapping config."
            )
        return out

    def _post_json(self, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Authorization": f"Api-Key {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        self.logger.info(
            "wordstat.request endpoint=%s mode=%s payload_keys=%s",
            self.endpoint,
            self.request_mode,
            sorted(payload.keys()),
        )

        for attempt in range(1, self.retry_attempts + 1):
            req = request.Request(url=self.endpoint, data=body, headers=headers, method="POST")
            try:
                with request.urlopen(req, timeout=self.timeout_sec) as resp:
                    raw = resp.read().decode("utf-8")
                    parsed = json.loads(raw)
                    self.logger.info("wordstat.response status=ok size=%s", len(raw))
                    return parsed
            except error.HTTPError as exc:
                status = getattr(exc, "code", 0)
                details = exc.read().decode("utf-8", errors="ignore") if hasattr(exc, "read") else ""
                if status == 429:
                    if attempt < self.retry_attempts:
                        self._sleep_backoff(attempt)
                        continue
                    raise WordstatRateLimitError(
                        f"Wordstat rate limit exceeded (HTTP 429). endpoint={self.endpoint}. details={details[:500]}"
                    ) from exc
                if status >= 500 and attempt < self.retry_attempts:
                    self._sleep_backoff(attempt)
                    continue
                raise WordstatClientError(
                    f"Wordstat HTTP error status={status} endpoint={self.endpoint}. details={details[:500]}"
                ) from exc
            except error.URLError as exc:
                if attempt < self.retry_attempts:
                    self._sleep_backoff(attempt)
                    continue
                raise WordstatClientError(f"Wordstat network error endpoint={self.endpoint}: {exc}") from exc
            except TimeoutError as exc:
                if attempt < self.retry_attempts:
                    self._sleep_backoff(attempt)
                    continue
                raise WordstatClientError(f"Wordstat timeout endpoint={self.endpoint}: {exc}") from exc
            except json.JSONDecodeError as exc:
                raise WordstatClientError(f"Wordstat endpoint returned non-JSON response from {self.endpoint}") from exc

        raise WordstatClientError("Wordstat request failed after retries")

    def _build_request_payload(self, keyword: str) -> dict[str, Any]:
        if self.request_template_json.strip():
            try:
                template = json.loads(self.request_template_json)
            except json.JSONDecodeError as exc:
                raise WordstatClientError("WORDSTAT_REQUEST_TEMPLATE_JSON is not valid JSON") from exc
            return self._replace_tokens(template, keyword)

        # default pragmatic schema for custom endpoint
        return {
            "folder_id": self.folder_id,
            "query": keyword,
        }

    def _replace_tokens(self, node: Any, keyword: str) -> Any:
        if isinstance(node, dict):
            return {k: self._replace_tokens(v, keyword) for k, v in node.items()}
        if isinstance(node, list):
            return [self._replace_tokens(v, keyword) for v in node]
        if isinstance(node, str):
            return node.replace("{folder_id}", self.folder_id).replace("{query}", keyword)
        return node

    def _extract_keywords(self, data: dict[str, Any]) -> list[WordstatKeyword]:
        items = self._get_by_path(data, self.response_items_path)
        if not isinstance(items, list):
            items = []

        out: list[WordstatKeyword] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            phrase = str(
                item.get("phrase")
                or item.get("keyword")
                or item.get("query")
                or item.get("text")
                or item.get("Phrase")
                or ""
            ).strip()
            impressions_raw = (
                item.get("impressions")
                or item.get("shows")
                or item.get("count")
                or item.get("Shows")
                or 0
            )
            try:
                impressions = int(float(impressions_raw))
            except (TypeError, ValueError):
                impressions = 0
            if phrase:
                out.append(WordstatKeyword(phrase=phrase, impressions=max(0, impressions)))
        return out

    def _get_by_path(self, data: Any, path: str) -> Any:
        current = data
        for part in (path or "").split("."):
            if not part:
                continue
            if not isinstance(current, dict):
                return None
            current = current.get(part)
        return current

    def _sleep_backoff(self, attempt: int) -> None:
        delay = self.retry_base_delay_sec * (2 ** (attempt - 1))
        self.logger.warning("wordstat.retry attempt=%s delay_sec=%.2f", attempt, delay)
        time.sleep(delay)

    @staticmethod
    def _collect_demo(seeds: Iterable[str]) -> list[WordstatKeyword]:
        rows: list[WordstatKeyword] = []
        for seed in seeds:
            s = seed.strip()
            if not s:
                continue
            rows.append(WordstatKeyword(phrase=s, impressions=max(10, len(s) * 13)))
            rows.append(WordstatKeyword(phrase=f"{s} цена", impressions=max(5, len(s) * 9)))
        return rows
