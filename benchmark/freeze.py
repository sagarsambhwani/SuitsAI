"""Read-only check of the strict baseline and public PDF fixtures."""
import hashlib
import json
from pathlib import Path

from strict_probe import CASES, PAGES

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "evidence/with-pypdf.json").read_text())
TARGETS = [("rbi-atm", 4), ("rbi-liability", 5), ("union", 14),
           ("union", 22), ("indusind", 14)]


def manifest():
    for name in PAGES:
        data = (ROOT / f"downloads/{name}.pdf").read_bytes()
        if hashlib.sha256(data).hexdigest() != BASE[name]["sha256"]:
            raise ValueError(f"Unexpected PDF revision: {name}")
    prior = BASE["contradiction_check"]
    if [(x["draft"], x["expected"]) for x in prior] != [(s, y) for _, s, y in CASES]:
        raise ValueError("Baseline cases changed")
    return {"documents": len(PAGES), "locations": len(TARGETS),
            "correct_locations": sum(p in BASE[n][f"p{p}"]["obligation_pages"] for n, p in TARGETS),
            "controls": len(prior),
            "missed": sum(x["expected"] and not x["flagged"] for x in prior),
            "pairs_completed": sum(isinstance(x, dict) for x in BASE["gap_node"].values())}


if __name__ == "__main__":
    print(json.dumps(manifest(), indent=2))
