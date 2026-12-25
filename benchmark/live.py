import asyncio
from services.review.models import LocalModels


async def probe():
    models = LocalModels()
    items = ["Complaints must be resolved within 12 days.", "Complaints are resolved within 20 days."]
    vectors = await models.embed(items)
    assert len(vectors) == 2 and vectors[0] != vectors[1]
    print(models.embedder, len(vectors[0]), flush=True)
    print(models.model, await models.compare(*items))


if __name__ == "__main__":
    asyncio.run(probe())
