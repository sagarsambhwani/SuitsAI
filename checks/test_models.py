import pytest
from pydantic import ValidationError
from services.review.models import LocalModels, Opinion


def test_invalid_output():
    with pytest.raises(ValidationError):
        Opinion.model_validate_json('{"relation":"pass","reason":"looks fine"}')


async def test_failed_provider(monkeypatch):
    async def offline(*args, **kwargs):
        raise ConnectionError("offline")

    service = LocalModels()
    monkeypatch.setattr(service, "call", offline)
    with pytest.raises(ConnectionError):
        await service.compare("a", "b")
    with pytest.raises(ConnectionError):
        await service.embed(["abc"])
