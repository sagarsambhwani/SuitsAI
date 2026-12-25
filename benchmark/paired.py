"""Paired local evaluation. Neither prompt receives case identity or reference labels."""
import asyncio
import json
import time

import httpx

from benchmark.us_pairs import cases
from services.review.models import DeliberateModels, LocalModels
from services.review.scope import mismatch
from services.review.workflow import Citation, evaluate


class Measured(LocalModels):
    model = "lfm3:1.7b"
    timeout = 1500

    async def call(self, endpoint, **payload):
        payload["options"].update(num_predict=8192, num_ctx=16384)
        reply = await super().call(endpoint, **payload)
        self.record.update(stop=reply.get("done_reason"), tokens=reply.get("eval_count"))
        if reply.get("done_reason") == "stop":
            try:
                answer = json.loads(reply["message"]["content"])
                if isinstance(answer, dict):
                    self.record["raw"] = answer.get("relation")
                    self.record["length"] = len(answer.get("reason", ""))
                    self.record["terminal"] = answer.get("reason", "").strip().endswith((".", "!", "?", "。"))
            except (ValueError, TypeError, AttributeError):
                pass
        return reply


async def main():
    model = Measured()
    catalog = httpx.get(model.url + "tags", trust_env=False).json()["models"]
    digest = next(m["digest"] for m in catalog if m["name"] == model.model)
    if digest != "b36a103fe2f8fbe9df2ceec88b9cfdf842dc04aaabe2b4677d1acf8e16570b5d":
        raise ValueError("Unexpected model")
    for name, rule, policy, expected in cases():
        for version, method in [("prior", LocalModels.compare), ("trial", DeliberateModels.compare)]:
            blocked = bool(mismatch(rule, policy))
            row = model.record = dict(case=name, expected=expected, version=version, blocked=blocked)
            start = time.monotonic()
            opinion = None
            try:
                opinion = await method(model, rule, policy)
                row["accepted_label"] = opinion.relation
            except (ValueError, httpx.HTTPError, KeyError) as exc:
                row["error"] = type(exc).__name__
            if blocked or opinion is not None:
                pair = [Citation("", "", 1, 0, t) for t in (rule, policy)]
                row["workflow"] = evaluate(*pair, None if blocked else opinion).status
            row["seconds"] = round(time.monotonic()-start, 2)
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
