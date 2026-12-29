"""Cross-check a completed run against an existing Phase 25A page inventory."""
from . import NATIVE


def check_inventory(inventory, result):
    """Pure diagnostic. Never change observations or select a reader."""
    if inventory.get("schema") != 1 or result.get("schema") != 1:
        raise ValueError("Unsupported report version")
    if not inventory.get("sha256") or inventory["sha256"] != result["sha256"]:
        raise ValueError("Source identity changed")
    if (inventory["page_counts"] != result["page_counts"] or not result["aligned"]
            or len(inventory["pages"]) != result["page_counts"]["pypdf"]):
        raise ValueError("Unverified page sequence")
    if any(inventory["versions"][name] != result["versions"][name] for name in NATIVE):
        raise ValueError("Reader versions changed")
    if [p["page"] for p in inventory["pages"]] != list(range(1, len(inventory["pages"]) + 1)):
        raise ValueError("Invalid inventory order")
    seen, report = set(), []
    for record in result["pages"]:
        n = record["page"]
        if type(n) is not int or n in seen or not 1 <= n <= len(inventory["pages"]):
            raise ValueError("Invalid extraction page")
        seen.add(n)
        signal = inventory["pages"][n - 1]
        differences = {}
        for name in NATIVE:
            output = record["outputs"].get(name)
            previous = signal[name + "_nonspace"]
            if previous is None or not output or output["status"] not in ("ok", "blank"):
                differences[name] = None
            else:
                differences[name] = len("".join(output["text"].split())) - previous
        report.append(dict(page=n, nonspace_delta=differences,
                           inspection_errors=signal["errors"]))
    return report
