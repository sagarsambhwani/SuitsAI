"""Live HTTP contract and model smoke test using a disposable review database."""
import os
import secrets
from fastapi.testclient import TestClient
from services.review.app import create_app

if __name__ == "__main__":
    os.environ["REVIEW_DATABASE"] = "sqlite+aiosqlite://"
    for role in ["ANALYST", "CHECKER"]:
        os.environ["REVIEW_" + role] = secrets.token_hex(24)
    with TestClient(create_app(), base_url="http://localhost") as client:
        client.headers["Authorization"] = "Bearer " + os.environ["REVIEW_ANALYST"]
        docs = []
        for name, text in [("rule", "The bank must refund fees within 12 hours."),
                           ("policy", "The bank must refund fees within 20 hours.")]:
            res = client.post("/documents?name=" + name + ".txt", content=text.encode())
            res.raise_for_status()
            doc = res.json()
            docs.append(dict(document=doc["id"], digest=doc["digest"], start=0, page=1, text=text))
        a, b = docs
        hits = client.post("/search", json={"rule": a, "policy": b["document"]})
        hits.raise_for_status()
        assert hits.json()[0] == b
        response = client.post("/reviews", json={"rule": a, "policy": b})
        response.raise_for_status()
        result = response.json()
        print(result["model"], result["opinion"]["relation"], result["finding"], flush=True)
        assert result["finding"]["status"] == "possible_gap"
        path = "/reviews/" + result["run"]
        body = {"decision": "accept", "comment": "Confirmed the proposed longer deadline"}
        assert client.post(path, json=body).status_code == 403
        client.headers["Authorization"] = "Bearer " + os.environ["REVIEW_CHECKER"]
        client.post(path, json=body).raise_for_status()
        assert len(client.get(path).json()) == 2
        print("Analyst blocked from approval. Checker decision recorded.")
