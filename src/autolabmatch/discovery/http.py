"""Resilient stdlib HTTP client with polite rate limiting, retries, and disk caching."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


class HttpError(RuntimeError):
    """Raised when an HTTP request fails after retries."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class HttpClient:
    """Zero-dependency HTTP client tailored for scholarly APIs."""

    def __init__(
        self,
        *,
        user_agent: str = "AutoLabMatch/0.1 (https://github.com/MustafaIsmaeel/AutoLabMatch)",
        cache_dir: Path | None = None,
        cache_ttl_seconds: int = 86400,
        timeout: float = 20.0,
        max_retries: int = 3,
        min_interval_seconds: float = 0.2,
    ) -> None:
        self.user_agent = user_agent
        self.cache_dir = cache_dir
        self.cache_ttl_seconds = cache_ttl_seconds
        self.timeout = timeout
        self.max_retries = max_retries
        self.min_interval_seconds = min_interval_seconds
        self._last_request_by_host: dict[str, float] = {}

    def _cache_path(self, url: str) -> Path | None:
        if self.cache_dir is None:
            return None
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.cache"

    def _read_cache(self, url: str) -> str | None:
        path = self._cache_path(url)
        if path is None or not path.is_file():
            return None
        age = time.time() - path.stat().st_mtime
        if age > self.cache_ttl_seconds:
            return None
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return None

    def _write_cache(self, url: str, body: str) -> None:
        path = self._cache_path(url)
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        except OSError:
            pass

    def _respect_rate_limit(self, url: str) -> None:
        host = urllib.parse.urlparse(url).netloc
        now = time.monotonic()
        last = self._last_request_by_host.get(host)
        if last is not None:
            elapsed = now - last
            if elapsed < self.min_interval_seconds:
                time.sleep(self.min_interval_seconds - elapsed)
        self._last_request_by_host[host] = time.monotonic()

    def get_text(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        use_cache: bool = True,
    ) -> str:
        full_url = url
        if params:
            clean_params = {k: str(v) for k, v in params.items() if v is not None and v != ""}
            if clean_params:
                sep = "&" if "?" in url else "?"
                full_url = f"{url}{sep}{urllib.parse.urlencode(clean_params)}"

        if use_cache:
            cached = self._read_cache(full_url)
            if cached is not None:
                return cached

        req_headers = {"User-Agent": self.user_agent}
        if headers:
            req_headers.update(headers)

        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            self._respect_rate_limit(full_url)
            req = urllib.request.Request(full_url, headers=req_headers, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    text = resp.read().decode("utf-8", errors="replace")
                    if use_cache:
                        self._write_cache(full_url, text)
                    return text
            except urllib.error.HTTPError as exc:
                last_err = exc
                if exc.code in (429, 500, 502, 503, 504) and attempt + 1 < self.max_retries:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    sleep_for = float(retry_after) if retry_after and retry_after.isdigit() else (1.5 ** attempt)
                    time.sleep(min(sleep_for, 8.0))
                    continue
                body = ""
                try:
                    body = exc.read().decode("utf-8", errors="replace")[:300]
                except Exception:
                    pass
                raise HttpError(f"HTTP {exc.code} for {full_url}: {body}", status_code=exc.code) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_err = exc
                if attempt + 1 < self.max_retries:
                    time.sleep(1.5 ** attempt)
                    continue
                raise HttpError(f"Network error for {full_url}: {exc}") from exc

        raise HttpError(f"Failed to fetch {full_url}: {last_err}")

    def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        use_cache: bool = True,
    ) -> dict[str, Any]:
        req_headers = {"Accept": "application/json"}
        if headers:
            req_headers.update(headers)
        raw = self.get_text(url, params=params, headers=req_headers, use_cache=use_cache)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HttpError(f"Invalid JSON returned from {url}: {exc}") from exc
        if not isinstance(data, dict):
            return {"data": data}
        return data

    def post_json(
        self,
        url: str,
        *,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req_headers = {
            "User-Agent": self.user_agent,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if headers:
            req_headers.update(headers)

        req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=max(self.timeout, 45.0)) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw)
                return data if isinstance(data, dict) else {"data": data}
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            raise HttpError(f"HTTP {exc.code} from {url}: {detail}", status_code=exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise HttpError(f"Request failed for {url}: {exc}") from exc
