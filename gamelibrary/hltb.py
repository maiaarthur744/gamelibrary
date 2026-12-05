"""Look a game up on HowLongToBeat (how many hours it takes to finish).

HowLongToBeat has no public API. This does what its own web page does: reads the page to find where its search
lives, asks for a one-time token, then searches. That can break whenever the site changes, so every failure here
becomes a short message for the user and nothing else in the app depends on it.

All requests go through `net` (logged, counted, spaced out) and only happen when the user clicks the button for
one game: see `server.py`, which opens the network session around exactly one call to `search()`.
"""
import json
import os
import re
import time
from difflib import SequenceMatcher

import httpx

from . import net
from .grouping import normalize

PROVIDER = "hltb"
# Tests point this at a fake server; nothing else should set it.
BASE_URL = os.environ.get("GAMELIBRARY_HLTB_URL", "https://howlongtobeat.com").rstrip("/")
USER_AGENT = "Mozilla/5.0 (compatible; GameLibrary personal tool)"
MAX_SCRIPTS = 12  # chunks of the page's JavaScript read while looking for the search address
MAX_RESULTS = 8
FALLBACK_ENDPOINT = "/api/s"

# Remembered between lookups: where the search lives changes only when the site is redeployed.
_endpoint: str | None = None

_SCRIPT_SRC = re.compile(r'<script[^>]+src=["\']([^"\']*/_next/static/chunks/[^"\']+)["\']', re.IGNORECASE)
_SEARCH_CALL = re.compile(
    r'fetch\s*\(\s*["\']/api/([a-zA-Z0-9_/]+)[^"\']*["\']\s*,\s*{[^}]*method:\s*["\']POST["\'][^}]*}', re.DOTALL | re.IGNORECASE)


class HltbError(ValueError):
    """Shown to the user as is (ValueError messages are written for them)."""


def _headers(**extra) -> dict:
    return {"User-Agent": USER_AGENT, "Referer": BASE_URL + "/", **extra}


def _get(url: str, **kwargs) -> httpx.Response:
    try:
        return net.get(url, headers=_headers(), **kwargs)
    except httpx.HTTPError:
        raise HltbError("Não consegui falar com o HowLongToBeat. Verifique a internet e tente de novo.") from None


def _find_endpoint() -> str:
    """Where the page sends its searches, read from its own JavaScript. Falls back to the last known address."""
    page = _get(BASE_URL + "/")
    if page.status_code == 200:
        for src in _SCRIPT_SRC.findall(page.text)[:MAX_SCRIPTS]:
            script = _get(src if src.startswith("http") else BASE_URL + "/" + src.lstrip("/"))
            found = _SEARCH_CALL.search(script.text) if script.status_code == 200 else None
            if found:
                return "/api/" + found.group(1).rstrip("/")
    return FALLBACK_ENDPOINT


def _token(endpoint: str) -> dict | None:
    """The one-time token the search needs. None when the address does not answer (it may have moved)."""
    response = _get(f"{BASE_URL}{endpoint}/init", params={"t": int(time.time() * 1000)})
    if response.status_code != 200:
        return None
    try:
        data = response.json()
    except ValueError:
        raise HltbError("O HowLongToBeat respondeu algo que não entendi (talvez o site tenha mudado).") from None
    auth = {"token": data.get("token"), "key": None, "value": None}
    for name, value in data.items():  # the key/value pair has changed names before: match on the name loosely
        if re.search("key", name, re.I):
            auth["key"] = value
        elif re.search("val", name, re.I):
            auth["value"] = value
    return auth


def _payload(terms: str, auth: dict) -> dict:
    payload = {
        "searchType": "games", "searchTerms": terms.split(), "searchPage": 1, "size": 20,
        "searchOptions": {
            "games": {"userId": 0, "platform": "", "sortCategory": "popular", "rangeCategory": "main",
                      "rangeTime": {"min": 0, "max": 0},
                      "gameplay": {"perspective": "", "flow": "", "genre": "", "difficulty": ""},
                      "rangeYear": {"max": "", "min": ""}, "modifier": ""},
            "users": {"sortCategory": "postcount"}, "lists": {"sortCategory": "follows"},
            "filter": "", "sort": 0, "randomizer": 0,
        },
        "useCache": True,
    }
    if auth.get("key"):
        payload[auth["key"]] = auth["value"]
    return payload


def _search_once(endpoint: str, terms: str) -> httpx.Response | None:
    """None when the address did not even hand out a token."""
    auth = _token(endpoint)
    if auth is None:
        return None
    headers = _headers(**{"Content-Type": "application/json", "Accept": "*/*", "Origin": BASE_URL,
                          "x-auth-token": str(auth["token"]), "x-hp-key": str(auth["key"]), "x-hp-val": str(auth["value"])})
    try:
        return net.post(BASE_URL + endpoint, json=_payload(terms, auth), headers=headers, timeout=60)
    except httpx.HTTPError:
        raise HltbError("Não consegui falar com o HowLongToBeat. Verifique a internet e tente de novo.") from None


def _minutes(seconds) -> int | None:
    """HowLongToBeat sends seconds, and 0 for "nobody has reported this". Stored as minutes, None when unknown."""
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds <= 0:
        return None
    return max(round(seconds / 60), 1)


def similarity(wanted: str, found: str | None) -> float:
    if not found:
        return 0.0
    a, b = normalize(wanted), normalize(found)
    if a and a == b:
        return 1.0
    return SequenceMatcher(None, wanted.lower(), found.lower()).ratio()


def parse(raw: dict, wanted: str) -> dict:
    """One search result, as the page keeps it. Times are minutes (None = not reported)."""
    year = raw.get("release_world")
    developer = raw.get("profile_dev")
    return {
        "id": int(raw["game_id"]),
        "name": str(raw.get("game_name") or "")[:200],
        "year": year if isinstance(year, int) and 1950 <= year <= 2100 else None,
        "developer": developer[:200] if isinstance(developer, str) else "",
        "type": str(raw.get("game_type") or "game"),
        "main": _minutes(raw.get("comp_main")),
        "extra": _minutes(raw.get("comp_plus")),
        "full": _minutes(raw.get("comp_100")),
        "similarity": round(max(similarity(wanted, raw.get("game_name")), similarity(wanted, raw.get("game_alias"))), 3),
    }


def search(terms: str) -> list[dict]:
    """Best matches first. Must be called inside `net.session()` and `net.provider("hltb")`."""
    global _endpoint
    terms = " ".join(str(terms).replace("™", " ").replace("®", " ").replace("©", " ").split())
    if not terms:
        raise HltbError("Digite o nome do jogo para buscar.")
    response = None
    for attempt in (1, 2):
        if _endpoint is None:
            _endpoint = _find_endpoint()
        response = _search_once(_endpoint, terms)
        if response is not None and response.status_code == 200:
            break
        if attempt == 1:
            _endpoint = None  # the address may have moved: look for it once more
    else:
        _endpoint = None
        raise HltbError("O HowLongToBeat recusou a busca (talvez o site tenha mudado). Tente de novo mais tarde.")
    try:
        rows = json.loads(response.text)["data"]
        results = [parse(row, terms) for row in rows]
    except (ValueError, KeyError, TypeError):
        raise HltbError("O HowLongToBeat respondeu algo que não entendi (talvez o site tenha mudado).") from None
    results.sort(key=lambda r: (-r["similarity"], r["type"] != "game"))
    return results[:MAX_RESULTS]


def to_record(result: dict) -> dict:
    """A search result (as `search` returns it, or as the page sends it back) in the shape the store keeps."""
    if not isinstance(result, dict):
        raise TypeError("result must be an object")
    return {"hltb_id": result.get("id"), "name": result.get("name"), "main_minutes": result.get("main"),
            "extra_minutes": result.get("extra"), "full_minutes": result.get("full")}


def clear_cached_endpoint() -> None:
    global _endpoint
    _endpoint = None


def confident_match(results: list[dict], terms: str) -> dict | None:
    """The one result that can be saved without asking: its name is the title (nothing else is as close)."""
    if not results:
        return None
    top = results[0]
    rivals = [r for r in results[1:] if r["similarity"] >= top["similarity"] - 0.001]
    if top["similarity"] >= 1.0 and top["type"] == "game" and not rivals:
        return top
    return None
