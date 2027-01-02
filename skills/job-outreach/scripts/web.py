"""HTTP GET for the public JSON APIs the fetch scripts read."""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

GetJson = Callable[[str], Any]


class FetchError(RuntimeError):
    """A request that failed, with a message fit to show the user."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def http_get_json(url: str, user_agent: str, timeout: float) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def fetch_json(get_json: GetJson, url: str) -> Any:
    """Call get_json, turning network and format failures into FetchError."""
    try:
        return get_json(url)
    except urllib.error.HTTPError as exc:
        raise FetchError(f"HTTP {exc.code} from {url}", exc.code) from exc
    except (OSError, http.client.HTTPException) as exc:  # also a connection that breaks in the middle of a reply
        raise FetchError(f"could not reach {url}: {getattr(exc, 'reason', exc) or type(exc).__name__}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise FetchError(f"unexpected non-JSON response from {url}") from exc


def http_get_page(url: str, user_agent: str, timeout: float, max_bytes: int = 3_000_000) -> tuple[str, str]:
    """The address a page ended up at after redirects, and its text."""
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        raw = resp.read(max_bytes)
        try:
            return resp.geturl(), raw.decode(charset, errors="replace")
        except LookupError:  # the page names a charset that does not exist
            return resp.geturl(), raw.decode("utf-8", errors="replace")
