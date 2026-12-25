from fastapi.testclient import TestClient
import pytest
from services.review.app import create_app


def test_private_workspace(monkeypatch):
    monkeypatch.setenv("REVIEW_DATABASE", "sqlite+aiosqlite://")
    monkeypatch.setenv("REVIEW_ANALYST", "a" * 32)
    monkeypatch.setenv("REVIEW_CHECKER", "a" * 32)
    with pytest.raises(RuntimeError):
        create_app()
    monkeypatch.setenv("REVIEW_CHECKER", "b" * 32)
    with TestClient(create_app(), base_url="http://localhost") as client:
        assert client.get("/").status_code == 200
        assert client.get("/static/review.js").status_code == 200
        assert client.get("/session").status_code == 401
        client.headers["Authorization"] = "Bearer " + "a"*32
        assert client.get("/session").json()["role"] == "analyst"
        assert client.post("/reviews/abc", json={"decision": "accept", "comment": "ok"}).status_code == 403
        assert client.post("/documents?name=bad.pdf", content=b"fake").status_code == 422
        doc = client.post("/documents?name=real.txt", content=b"Source text").json()
        assert client.get("/documents/" + doc["id"]).json()["pages"][0]["text"] == "Source text"
        client.headers["Authorization"] = "Bearer " + "b"*32
        assert client.post("/documents?name=b.txt", content=b"abc").status_code == 403
        assert client.get("/session").json()["role"] == "checker"
        assert client.get("/api/v1/auth").status_code == 404
