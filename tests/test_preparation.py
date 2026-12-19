from datetime import date, timedelta
import sqlite3
from fastapi.testclient import TestClient
from app.api import create_app


def test_preparation(tmp_path):
    path = tmp_path / "db"
    c = TestClient(create_app(path, demo=False))
    sid = c.post("/sessions", json={"player": "test"}).json()["id"]
    today = date.today()
    root = "/preparation/test"
    assert (
        c.post(
            root,
            json=dict(
                name="Open",
                event=str(today + timedelta(days=10)),
                control="90+30",
                minutes=30,
                days=list(range(7)),
                objective="otb",
            ),
        ).json()["scheduled"]
        == 10
    )
    assert c.post(root + "/" + str(today), json={"action": "done"}).is_success
    assert c.get(root).json()["schedule"][0]["done"]
    assert c.get("/preparation/other").status_code == 404
    for _ in range(3):
        assert c.post("/calculations/test", json={"weekly": True}).is_success
    assert c.post("/calculations/test", json={"weekly": True}).status_code == 409
    with sqlite3.connect(path) as db:
        ids = {x[0] for x in db.execute("SELECT puzzle FROM assessment_pool")}
    assert len(ids) == 12
    recs = c.get(
        "/users/test/recommendations", params=dict(session=sid, size=50)
    ).json()
    assert recs and not ids.intersection(x["id"] for x in recs)
