import asyncio

import pytest

from tests.voice_engine.fakes import make_env


@pytest.fixture
def env(tmp_path):
    return make_env(tmp_path)


def run(coro):
    """Run an async coroutine from a synchronous test (no pytest-asyncio needed)."""
    return asyncio.run(coro)
