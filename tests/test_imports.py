from fastapi.testclient import TestClient
from app.api import create_app
from src.integrations import providers as remote
from src.integrations.pgn import normalize
import pytest
from urllib.parse import parse_qs, urlparse

PGN = """[Event "Fixture"]
[Date "2024.??.??"]
[White "Sample"]
[Black "Other"]
[Result "0-1"]

1. f3 e5 2. g4 Qh4# 0-1
"""


@pytest.fixture
def client(tmp_path):
    c = TestClient(create_app(tmp_path / "db", demo=False))
    c.post("/users", json={"player": "test"})
    return c


def test_pgn(client):
    for text in [PGN.replace("Qh4#", "Qe1"), PGN.replace("0-1", "*")]:
        with pytest.raises(ValueError):
            normalize(text, ["Sample"])
    with pytest.raises(ValueError):
        normalize(PGN)
    r = client.post(
        "/history/test/pgn", json={"text": PGN + "\n" + PGN, "aliases": ["sample"]}
    ).json()
    assert (r["imported"], r["skipped"]) == (1, 1)
    assert client.post("/history/test/remove/pgn", json={}).status_code == 400


class Fake:
    status_code = 200
    headers = {}

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def test_chesscom(client, monkeypatch):
    def req(method, url, **kw):
        if url.endswith("stats"):
            return Fake({"chess_blitz": {"last": {"rating": 1400}}})
        if url.endswith("archives"):
            return Fake(
                {"archives": ["https://api.chess.com/pub/player/sample/games/2024/01"]}
            )
        if "/games/" in url:
            return Fake(
                {
                    "games": [
                        dict(
                            url="fixture",
                            time_class="blitz",
                            rules="chess",
                            end_time=1705000000,
                            pgn=PGN,
                        )
                    ]
                }
            )
        return Fake(dict(player_id=2, username="Sample"))

    monkeypatch.setattr(remote.requests, "request", req)
    root = "/history/test/"
    key = client.post(
        root + "public", json={"username": "sample", "consent": True}
    ).json()["id"]
    for _ in range(2):
        assert client.post(root + "sync/" + key, json={"consent": True}).is_success
    assert client.get(root + "accounts").json()["accounts"][0]["games"] == 1
    assert client.post(root + "disconnect/" + key).is_success
    assert client.post(root + "remove/" + key, json={"confirm": True}).is_success
    assert not client.get(root + "export").json()["history_games"]


def test_oauth(client, monkeypatch):
    store = {}

    def vault(k, v=None):
        if v is not None:
            store[k] = v
        return store.get(k)

    monkeypatch.setattr("app.imports.secret", vault)
    monkeypatch.setattr(
        remote,
        "request",
        lambda url, *a, **k: Fake(
            dict(access_token="secret-token", expires_in=3600)
            if url.endswith("token")
            else dict(username="Sample", id="sample")
        ),
    )

    def lines(path, params, token=None):
        if "activity" in path:
            yield dict(
                date=1705000000000,
                win=False,
                puzzle=dict(id="outside", rating=1400, themes=["fork"]),
            )
        else:
            yield dict(
                id="fake",
                variant="standard",
                speed="rapid",
                lastMoveAt=1705000000000,
                pgn=PGN,
                status="mate",
            )

    monkeypatch.setattr(remote, "lines", lines)
    root = "/history/test/"
    url = client.post(root + "authorize", json={"consent": True}).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    assert client.get("/lichess/callback?state=bad&code=fake").status_code == 400
    assert (
        client.get(
            "/lichess/callback?state=" + state + "&code=fake", follow_redirects=False
        ).status_code
        == 303
    )
    key = next(iter(store))
    client.post(root + "sync/" + key, json={"consent": True})
    data = client.get(root + "export")
    assert "secret-token" not in data.text
    assert data.json()["external_puzzle_attempts"][0]["puzzle"] == "outside"
    assert client.post(root + "disconnect/" + key).is_success and not store[key]


def test_pagination_and_retry(monkeypatch):
    calls = []

    def lines(path, params, token):
        calls.append(dict(params))
        if len(calls) == 1:
            yield from ({"date": i} for i in range(200, 100, -1))

    monkeypatch.setattr(remote, "lines", lines)
    assert len(list(remote.activity("x"))) == 100 and calls[1]["before"] == 101
    r = Fake({})
    r.status_code = 429
    seq = iter([r, Fake({})])
    sleep = []
    monkeypatch.setattr(remote.requests, "request", lambda *a, **k: next(seq))
    monkeypatch.setattr(remote.time, "sleep", sleep.append)
    assert remote.request(
        "https://lichess.org/api/account"
    ).status_code == 200 and sleep == [60]


def test_activity_cutoff(monkeypatch):
    monkeypatch.setattr(remote, "lines", lambda *_: iter([{"date": 120}, {"date": 98}]))
    assert list(remote.activity("token", 100)) == [{"date": 120}]
    with pytest.raises(ValueError):
        normalize(PGN.rsplit("0-1", 1)[0], ["Sample"])


def test_reopen_preserves_history(tmp_path):
    path = tmp_path / "reopen.sqlite"

    def app():
        return TestClient(create_app(path, demo=False))

    c = app()
    c.post("/users", json={"player": "test"})
    c.post("/history/test/pgn", json={"text": PGN, "side": "Black"})
    before = c.get("/history/test/export").json()
    assert before["history_games"][0]["color"] == "Black"
    assert app().get("/history/test/export").json() == before
