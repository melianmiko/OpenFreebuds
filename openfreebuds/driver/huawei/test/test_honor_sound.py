from unittest.mock import AsyncMock

import pytest

from openfreebuds.driver.huawei.handler.honor_properties import OfbHonorPropertiesHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError


@pytest.mark.asyncio
@pytest.mark.parametrize(("reported", "accepted"), [(1, True), (0, False)])
@pytest.mark.parametrize("acknowledged", [True, False])
async def test_spatial_audio_verifies_honor_property_readback(reported, accepted, acknowledged):
    handler = OfbHonorPropertiesHandler()
    handler.driver = AsyncMock()
    async def send(package):
        if package.command_id == b"\x01\x39":
            if not acknowledged:
                raise TimeoutError
            return HuaweiSppPackage(b"\x01\x39", [(0x7f, bytes.fromhex("000186a0"))])
        await handler.on_package(HuaweiSppPackage(b"\x01\x3a", [
            (0x81, bytes.fromhex("82 12 03 04 00000006 04 04 00000000 05 04 000000") + bytes([reported])),
        ]))

    handler.driver.send_package.side_effect = send

    if accepted:
        await handler.set_property("sound", "spatial_audio", "true")
    else:
        with pytest.raises(OfbDriverError):
            await handler.set_property("sound", "spatial_audio", "true")

    write, read = [call.args[0] for call in handler.driver.send_package.await_args_list]
    assert write.command_id == b"\x01\x39"
    assert write.parameters == {1: b"\0\0\0\x06", 2: b"\0" * 4, 3: b"\0\0\0\x01"}
    assert read.command_id == b"\x01\x3a"
    assert read.find_param(1) == bytes.fromhex("02 0e 03 04 00000006 04 04 00000000 05 00")
    handler.driver.put_property.assert_awaited_once_with(
        "sound", None, {"spatial_audio": "true" if accepted else "false"}, extend_group=True,
    )
