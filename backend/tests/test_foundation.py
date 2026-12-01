from __future__ import annotations

import pytest

from app.errors import UnauthorizedError
from app.models.schemas import Envelope
from app.services.auth import get_user_by_token, hash_token

from .conftest import TEST_TOKEN


@pytest.mark.asyncio
async def test_health_uses_envelope(client):
    response = await client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["data"]["service"] == "researchbridge"
    assert payload["sources"] == []
    assert payload["warnings"] == []
    assert payload["error"] is None
    Envelope.model_validate(payload)


@pytest.mark.asyncio
async def test_token_is_hashed_and_looked_up_normally(db_session, test_user):
    assert test_user.api_token_hash == hash_token(TEST_TOKEN)
    assert TEST_TOKEN != test_user.api_token_hash
    found = await get_user_by_token(db_session, TEST_TOKEN)
    assert found.id == test_user.id


@pytest.mark.asyncio
async def test_bad_token_is_rejected(db_session, test_user):
    with pytest.raises(UnauthorizedError):
        await get_user_by_token(db_session, "wrong-token")


@pytest.mark.asyncio
async def test_protected_route_requires_bearer(client):
    response = await client.get("/v1/library")
    assert response.status_code in {401, 404}
    if response.status_code == 401:
        assert response.json()["error"]["code"] == "UNAUTHORIZED"
