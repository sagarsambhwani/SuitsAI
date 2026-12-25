"""Rank page-local policy windows. A nearest neighbour is only a suggestion."""
from .scope import candidates


async def rank(models, rule, policy, limit=3):
    spans = list(candidates(policy, rule))
    if not rule.strip() or len(spans) > 1200:
        raise ValueError("Missing evidence or too many windows")
    if not spans:
        return []
    query, *vectors = await models.embed(
        ["search_query: " + rule] + ["search_document: " + p.text for p in spans]
    )
    scored = [(sum(x * y for x, y in zip(query, vec, strict=True)), p)
              for vec, p in zip(vectors, spans, strict=True)]
    results = []
    for score, p in sorted(scored, key=lambda pair: -pair[0]):
        results.append((score, p))
        if len(results) == limit:
            break
    return results
