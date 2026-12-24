import asyncio
import unittest

from app.p2_core import Launch
from app.p2_store import begin, claim_launch, consume


class MemoryCache:
    def __init__(self) -> None:
        self.rows: dict[str, bytes] = {}

    async def get(self, name: str) -> bytes | None:
        value = self.rows.get(name)
        await asyncio.sleep(0)
        return value

    async def set(self, name: str, value: bytes, *, ex: int, nx: bool) -> bool:
        if nx and name in self.rows:
            return False
        self.rows[name] = value
        return True

    async def eval(self, script: str, numkeys: int, *args: str | bytes) -> int:
        name, old, new = args
        assert isinstance(name, str) and isinstance(new, bytes)
        if self.rows.get(name) != old:
            return 0
        if new:
            self.rows[name] = new
        else:
            del self.rows[name]
        return 1


class StoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_launch_replay(self) -> None:
        cache = MemoryCache()
        launch = Launch(1, "fixture")
        self.assertTrue(await claim_launch(cache, launch))
        self.assertFalse(await claim_launch(cache, launch))

    async def test_concurrent_use(self) -> None:
        args = (MemoryCache(), bytes(range(32)), "demo:1", "demo@example.test")
        code = await begin(*args, now=100)
        assert code is not None
        self.assertIsNone(await begin(*args, now=101))
        results = await asyncio.gather(
            *(consume(*args, code, now=102) for _ in range(8))
        )
        self.assertEqual(sum(results), 1)

    async def test_concurrent_failures(self) -> None:
        args = (MemoryCache(), bytes(range(32)), "demo:1", "demo@example.test")
        code = await begin(*args, now=100)
        assert code is not None
        await asyncio.gather(*(consume(*args, "bad", now=101) for _ in range(5)))
        self.assertFalse(await consume(*args, code, now=102))
