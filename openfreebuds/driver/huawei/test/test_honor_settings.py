from unittest.mock import AsyncMock

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler.honor_properties import OfbHonorPropertiesHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage


@pytest.mark.asyncio
async def test_missing_gesture_read_does_not_hide_other_settings():
    driver = FbDriverHuaweiGenericFixture([OfbHonorPropertiesHandler()], {})

    async def reply(request):
        record = request.find_param(1)
        if record == bytes.fromhex("02 0e 03 04 00000004 04 04 00000002 05 00"):
            raise TimeoutError
        value = b"\x82\x12" + record[2:-1] + b"\x04" + bytes(4)
        await driver._handle_raw_pkg(HuaweiSppPackage(request.command_id, [(0x81, value)]).to_bytes())

    driver.send_package = AsyncMock(side_effect=reply)
    await driver.start()

    assert await driver.get_property("sound", "equalizer_preset") == "equalizer_preset_default"
    assert await driver.get_property("config", "auto_pause") == "false"
    assert await driver.get_property("action", "double_tap_left") is None
    assert await driver.get_property("action", "double_tap_right") == "tap_action_pause"


@pytest.mark.asyncio
async def test_honor_read_ignores_a_reply_for_another_property():
    handler = OfbHonorPropertiesHandler()
    driver = FbDriverHuaweiGenericFixture([handler], {})

    request = HuaweiSppPackage(b"\x01\x3a", [(1, bytes.fromhex("02 0e 03 04 00000003 04 04 00000005 05 00"))])
    other = HuaweiSppPackage(b"\x01\x3a", [(0x81, bytes.fromhex("82 12 03 04 00000003 04 04 00000006 05 04 00000001"))])
    wanted = HuaweiSppPackage(b"\x01\x3a", [(0x81, bytes.fromhex("82 12 03 04 00000003 04 04 00000005 05 04 00000002"))])
    driver.package_response_model[request.to_bytes()] = [other.to_bytes(), wanted.to_bytes()]
    # Attach the handler without the unrelated startup reads.
    driver._add_on_package_handler(handler)
    handler.driver = driver

    assert await handler._read(3, 5) == 2


@pytest.mark.asyncio
async def test_honor_rejects_hidden_ai_recording_gesture():
    handler = OfbHonorPropertiesHandler()
    handler.driver = AsyncMock()
    with pytest.raises(ValueError):
        await handler.set_property("action", "triple_tap_left", "tap_action_ai_recording")
    handler.driver.send_package.assert_not_awaited()
