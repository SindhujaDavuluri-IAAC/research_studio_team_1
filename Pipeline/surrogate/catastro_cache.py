"""A file cache for every Catastro reply, so a stopped Poblenou run restarts without asking Catastro again.

The step 01 / step 05 / step 07 functions call requests.get directly. install() hands those modules a stand-in for
`requests` whose get() first looks in data/surrogate/catastro_cache/ (one file per URL + parameters) and only then
asks the network; their own code is not changed. The folder is git-ignored by its own .gitignore (not committed).
"""
from __future__ import annotations

import hashlib
import json
import types

import requests as _requests

from surrogate.collect_runs import DATA

CACHE = DATA / "surrogate" / "catastro_cache"
stats = {"hits": 0, "fetched": 0}
written: list = []          # cache files this process added (prefetch_catastro --zip packs only these)


class LimitReached(RuntimeError):
    """Catastro refuses more requests from this address for the rest of the hour."""


class CacheMiss(RuntimeError):
    """Offline mode: the reply is not in the cache, and no request is sent."""


OFFLINE = False     # True: never ask Catastro; a reply that is not cached raises CacheMiss


class _Reply:
    def __init__(self, text: str, status_code: int = 200):
        self.text, self.status_code = text, status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise _requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return json.loads(self.text)


def _key(url, params) -> str:
    raw = url + "?" + json.dumps(params or {}, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def get(url, params=None, timeout=None, **kw):
    CACHE.mkdir(parents=True, exist_ok=True)
    gi = CACHE / ".gitignore"
    if not gi.exists():
        gi.write_text("*\n", encoding="utf-8")
    path = CACHE / f"{_key(url, params)}.txt"
    if path.exists():
        stats["hits"] += 1
        return _Reply(path.read_text(encoding="utf-8"))
    if OFFLINE:
        stats["missed"] = stats.get("missed", 0) + 1
        raise CacheMiss(f"not in the Catastro cache (offline): {url.split('/')[-1]} {params}")
    r = _requests.get(url, params=params, timeout=timeout, **kw)
    stats["fetched"] += 1
    if r.status_code == 403 and "limite de peticiones" in r.text:
        stats["refused"] = stats.get("refused", 0) + 1
        raise LimitReached("Catastro hourly request limit reached (403 'limite de peticiones por hora')")
    if r.status_code == 200:
        path.write_text(r.text, encoding="utf-8")       # only good replies are kept
        written.append(path)
    return _Reply(r.text, r.status_code)


cached_requests = types.SimpleNamespace(get=get, HTTPError=_requests.HTTPError,
                                        RequestException=_requests.RequestException)


def install():
    """Point the Catastro callers at the cached get (for this process only)."""
    import run_all_properties
    from step01_select_host import catastro, parcels
    for m in (catastro, parcels, run_all_properties):
        m.requests = cached_requests
