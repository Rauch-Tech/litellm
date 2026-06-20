from __future__ import annotations

from typing import Dict, Optional

import pytest

from litellm.proxy._types import UserAPIKeyAuth, hash_token
from litellm.proxy.auth.resolvers.store import DbIdentityStore


class _FakeCache:
    """Stands in for the DualCache get_key_object reads. It returns a cache hit
    before the DB is touched, so seeding it exercises resolve_key without a
    database (a non-None prisma client is still required; it is never reached on
    a hit)."""

    def __init__(self, entries: Optional[Dict[str, object]] = None) -> None:
        self._entries = entries or {}

    async def async_get_cache(self, key, *args, **kwargs):
        return self._entries.get(key)

    async def async_set_cache(self, *args, **kwargs):
        return None


async def test_resolve_key_returns_the_key_object_from_the_lookup():
    raw = "sk-live-abc"
    key = UserAPIKeyAuth(token=hash_token(raw), user_id="u-1", team_id="t-1")
    store = DbIdentityStore(object(), _FakeCache({hash_token(raw): key}))

    resolved = await store.resolve_key(hashed_token=hash_token(raw))

    assert resolved.user_id == "u-1"
    assert resolved.team_id == "t-1"


async def test_resolve_key_raises_without_a_db_connection():
    store = DbIdentityStore(None, _FakeCache())
    with pytest.raises(Exception):
        await store.resolve_key(hashed_token="missing")
