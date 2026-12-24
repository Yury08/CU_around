"""Redis adapter for P1's binary asyncio client."""

import json
from dataclasses import asdict
from typing import Protocol

from app.p2_core import Challenge, Launch, issue, redeem


class Cache(Protocol):
    async def get(self, name: str) -> bytes | None: ...
    async def set(self, name: str, value: bytes, *, ex: int, nx: bool) -> object: ...
    async def eval(self, script: str, numkeys: int, *args: str | bytes) -> int: ...


CAS = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
if ARGV[2] == '' then
    redis.call('DEL', KEYS[1])
else
    redis.call('SET', KEYS[1], ARGV[2], 'KEEPTTL')
end
return 1
"""


async def claim_launch(cache: Cache, launch: Launch) -> bool:
    return bool(
        await cache.set("p2:launch:" + launch.replay_key, b"1", ex=331, nx=True)
    )


def encode(state: Challenge) -> bytes:
    return json.dumps(asdict(state)).encode()


async def begin(
    cache: Cache,
    key: bytes,
    subject: str,
    email: str,
    *,
    now: int,
    ttl: int = 600,
    attempts: int = 5,
    cooldown: int = 60,
) -> str | None:
    state, code = issue(key, subject, email, now=now, ttl=ttl, attempts=attempts)
    if not await cache.set("p2:cooldown:" + subject, b"1", ex=cooldown, nx=True):
        return None
    if not await cache.set("p2:code:" + subject, encode(state), ex=ttl, nx=False):
        return None
    return code


async def consume(
    cache: Cache, key: bytes, subject: str, email: str, code: str, *, now: int
) -> bool:
    name = "p2:code:" + subject
    raw = await cache.get(name)
    if raw is None:
        return False
    state = Challenge(**json.loads(raw))
    for _ in range(state.attempts):
        updated, accepted = redeem(state, key, subject, email, code, now=now)
        if await cache.eval(CAS, 1, name, raw, encode(updated) if updated else b""):
            return accepted
        raw = await cache.get(name)
        if raw is None:
            return False
        current = Challenge(**json.loads(raw))
        if current.nonce != state.nonce:
            return False
        state = current
    return False
