"""Build a readable case matrix from the archived model replies."""
import json
from .audit import audit, decode
from .task import HERE, MODELS, FIELDS, read, valid


def cell(case, answer):
    if not valid(answer):
        return "Invalid"
    selected = set(answer["evidence"])
    target = set(case["gold"]["evidence"])
    if all(set(answer[name]) == set(case["gold"][name]) for name in FIELDS):
        return "**Full match**"
    if selected == target:
        return "Role error"
    if target <= selected:
        return f"+{len(selected - target)}"
    return f"−{len(target - selected)} / +{len(selected - target)}"


def matrix(rows):
    audit(rows)
    cases = read("cases.json")
    answers = {(r["id"], r["model"]): decode(r) for r in rows}
    table = ["| Case | LFM3 1.7B | Qwen3.5 2B | Qwen3 4B |", "|---|---:|---:|---:|"]
    for case in cases:
        key = case["id"]
        results = [cell(case, answers[key, m]) for m in MODELS]
        table.append("| " + " | ".join([key] + results) + " |")
    return "\n".join(table)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(matrix([json.loads(line) for line in (HERE / "responses.jsonl").read_bytes().splitlines()]))
