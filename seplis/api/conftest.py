import sys
from collections.abc import AsyncGenerator

import freezegun
import pytest_asyncio
import respx2
from httpx2 import ASGITransport, AsyncClient

from seplis import config
from seplis.api.database import database
from seplis.api.main import app

freezegun.configure(
    extend_ignore_list=[
        name
        for name in sys.modules
        if name.startswith('seplis.api.') and ('.schemas' in name or '.routes' in name)
    ]
)


@pytest_asyncio.fixture(scope='function')
async def client(respx2_mock: respx2.MockRouter) -> AsyncGenerator[AsyncClient]:
    respx2_mock.route(url__startswith=config.api.typesense.host).pass_through()
    await database.setup_test()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url='http://test'
    ) as ac:
        yield ac
    await database.close_test()


@pytest_asyncio.fixture(scope='function')
async def db() -> AsyncGenerator[None]:
    await database.setup_test()
    yield
    await database.close_test()
