"""Documented, serial HTTP reads. No provider-supplied URLs are followed."""

import re
import json
import requests
import time
import threading
from datetime import datetime, timezone
from urllib.parse import quote

LICHESS = "https://lichess.org"
CHESSCOM = "https://api.chess.com/pub/player/"
lock = threading.Lock()


class ProviderError(ValueError):
    pass


def request(url, token=None, method="GET", stream=False, **kw):
    headers = {
        "User-Agent": "ChessSense local training (github.com/Calvinzheng123/chess-puzzle-difficulty)"
    }
    if stream:
        headers["Accept"] = "application/x-ndjson"
    if token:
        headers["Authorization"] = "Bearer " + token
    with lock:
        for i in range(3):
            try:
                r = requests.request(
                    method,
                    url,
                    headers=headers,
                    timeout=(6, 45),
                    allow_redirects=False,
                    stream=stream,
                    **kw,
                )
            except requests.RequestException:
                if i == 2:
                    raise ProviderError("Network unreachable") from None
                time.sleep(2**i)
                continue
            if r.status_code in (401, 403):
                raise ProviderError("Authorization expired or denied. Reconnect.")
            if r.status_code in (404, 410):
                raise ProviderError("Account unavailable or renamed")
            if r.status_code == 429 or r.status_code >= 500:
                if i == 2:
                    raise ProviderError("Provider busy or rate limited. Retry later.")
                delay = r.headers.get("Retry-After", "0")
                time.sleep(
                    max(
                        60 if r.status_code == 429 else 2**i,
                        int(delay) if delay.isdigit() else 0,
                    )
                )
                continue
            if not 200 <= r.status_code < 300:
                raise ProviderError(f"Provider returned HTTP {r.status_code}")
            return r


def identity(platform, name, token=None):
    if token:
        user = request(LICHESS + "/api/account", token).json()
        return user["username"], str(user["id"]), user.get("perfs", {})
    if not re.fullmatch("[A-Za-z0-9_-]{2,50}", name):
        raise ProviderError("Invalid username")
    if platform == "chess.com":
        base = CHESSCOM + name.lower()
        u = request(base).json()
        stats = request(base + "/stats").json()
        return (
            u["username"],
            str(u["player_id"]),
            {
                k: v["last"]
                for k, v in stats.items()
                if isinstance(v, dict) and "last" in v
            },
        )
    u = request(LICHESS + "/api/user/" + name).json()
    return u["username"], str(u["id"]), u.get("perfs", {})


def lines(path, params, token=None):
    with request(LICHESS + path, token, stream=True, params=params) as r:
        for line in r.iter_lines():
            if line:
                yield json.loads(line)


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def games(platform, name, begin, end, limit, category, rated):
    count = 0
    if platform == "chess.com":
        base = CHESSCOM + quote(name.lower())
        for url in sorted(
            request(base + "/games/archives").json()["archives"], reverse=True
        ):
            match = re.search(r"/games/(\d{4})/(\d{2})$", url)
            if not match:
                continue
            month = "-".join(match.groups())
            if not iso(begin)[:7] <= month <= iso(end)[:7]:
                continue
            for g in reversed(
                request(base + "/games/" + month.replace("-", "/")).json()["games"]
            ):
                date = g.get("end_time", 0) * 1000
                if not begin <= date <= end or g.get("rules") != "chess":
                    continue
                if (
                    category
                    and g["time_class"] != category
                    or rated is not None
                    and g.get("rated") != rated
                ):
                    continue
                yield g["url"], g.get("pgn", ""), g["time_class"], iso(date)
                count += 1
                if limit and count >= limit:
                    return
    else:
        params = dict(
            until=end,
            finished="true",
            ongoing="false",
            pgnInJson="true",
            clocks="true",
            opening="true",
        )
        if begin:
            params["since"] = begin
        if limit:
            params["max"] = limit
        if rated is not None:
            params["rated"] = str(rated).lower()
        if category:
            params["perfType"] = category
        for g in lines("/api/games/user/" + quote(name), params):
            if (
                g.get("status") in ("started", "created", "aborted")
                or g.get("variant") != "standard"
            ):
                continue
            yield g["id"], g.get("pgn", ""), g["speed"], iso(g["lastMoveAt"])


def activity(token, since=0):
    params = {"max": 100}
    while True:
        page = list(lines("/api/puzzle/activity", params, token))
        yield from (row for row in page if row["date"] >= since)
        if len(page) < 100 or min(x["date"] for x in page) < since:
            return
        cursor = min(x["date"] for x in page)
        if cursor >= params.get("before", float("inf")):
            raise ProviderError("Activity cursor stalled")
        params["before"] = cursor
