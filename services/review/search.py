"""Rank page-local policy windows. A nearest neighbour is only a suggestion."""
from .documents import passages


async def rank(models, rule, policy, limit=3):
    candidates = list(passages(policy))
    if not rule.strip() or not candidates or len(candidates) > 1200:
        raise ValueError("Missing evidence or too many windows")
    query, *vectors = await models.embed(
        ["search_query: " + rule] + ["search_document: " + p.text for p in candidates]
    )
    scored = [(sum(x * y for x, y in zip(query, vec, strict=True)), p)
              for vec, p in zip(vectors, candidates, strict=True)]
    results = []
    for score, p in sorted(scored, key=lambda pair: -pair[0]):
        if not any(old.page == p.page and abs(old.start - p.start) < 400 for _, old in results):
            results.append((score, p))
        if len(results) == limit:
            break
    return results
