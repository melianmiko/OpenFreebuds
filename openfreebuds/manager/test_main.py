from unittest.mock import AsyncMock, Mock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from openfreebuds.exceptions import OfbNoDeviceError
from openfreebuds.manager.main import OfbManager
from openfreebuds.utils import stupid_rpc


@pytest.mark.asyncio
async def test_set_property_binds_a_write_to_the_active_driver():
    manager = OfbManager()
    manager._driver = Mock(device_address="first", set_property=AsyncMock())
    await manager.set_property("find_earbuds", "left", "true", device_address="first")
    manager._driver.set_property.assert_awaited_once_with("find_earbuds", "left", "true")

    manager._driver = Mock(device_address="second", set_property=AsyncMock())
    with pytest.raises(OfbNoDeviceError, match="active device changed"):
        await manager.set_property("find_earbuds", "left", "true", device_address="first")
    manager._driver.set_property.assert_not_awaited()

    await manager.set_property("find_earbuds", "left", "false")
    manager._driver.set_property.assert_awaited_once_with("find_earbuds", "left", "false")


@pytest.mark.asyncio
async def test_rpc_set_property_rejects_a_device_changed_after_confirmation(monkeypatch):
    manager = OfbManager()
    first = Mock(device_address="first", set_property=AsyncMock(return_value=None))
    second = Mock(device_address="second", set_property=AsyncMock(return_value=None))
    manager._driver = first
    manager._device_tags = ("HONOR", "first")

    async def handle_rpc(request):
        return await stupid_rpc._handle_rpc_call(manager, request, await request.json())

    app = web.Application()
    app.router.add_post("/__rpc__/{path}", handle_rpc)
    async with TestServer(app, host="127.0.0.1") as server:
        monkeypatch.setattr(stupid_rpc, "_PORT", server.port)
        client = OfbManager()
        client.role = "client"

        _, confirmed_address = await client.get_device_tags()
        manager._driver = second
        manager._device_tags = ("HONOR", "second")

        with pytest.raises(stupid_rpc.RemoteError, match="active device changed"):
            await client.set_property("find_earbuds", "left", "true", device_address=confirmed_address)
        first.set_property.assert_not_awaited()
        second.set_property.assert_not_awaited()

        await client.set_property("find_earbuds", "left", "false", device_address="second")
        second.set_property.assert_awaited_once_with("find_earbuds", "left", "false")

        result = {"earbuds_confirmed": False, "local_pairing_removed": True}
        second.set_property.return_value = result
        assert await client.set_property("dual_connect", "unpair_current", "host-id", device_address="second") == result
