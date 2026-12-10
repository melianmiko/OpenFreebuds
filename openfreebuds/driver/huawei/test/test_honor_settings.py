from unittest.mock import AsyncMock

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler.honor_anc_cycle import OfbHonorAncCycleHandler
from openfreebuds.driver.huawei.handler.honor_properties import OfbHonorPropertiesHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError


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


@pytest.mark.asyncio
@pytest.mark.parametrize(("reported_modes", "expected", "error"), [
    ([(1, 3), (2, 3)], "noise_control_on_aw", None),
    ([(1, 2), (2, 2)], "noise_control_off_on_aw", "did not apply"),
    ([(1, 3), (2, 2)], "", "did not apply"),
    ([(1, 3)], "", "did not report both"),
])
async def test_honor_anc_cycle_writes_both_earbuds_and_checks_readback(reported_modes, expected, error):
    read = bytes.fromhex("5a0007002b1901000200ff0f")
    write = HuaweiSppPackage(b"\x2b\x18", [(1, 3), (2, 3)]).to_bytes()
    ack = HuaweiSppPackage(b"\x2b\x18", [(3, 2)]).to_bytes()
    original = HuaweiSppPackage(b"\x2b\x19", [(1, 2), (2, 2), (3, bytes(range(1, 11)))]).to_bytes()
    replies = {read: [original], write: [ack]}
    driver = FbDriverHuaweiGenericFixture([OfbHonorAncCycleHandler()], replies)
    await driver.start()

    action = await driver.get_property("action", None)
    assert action["noise_control_left"] == "noise_control_off_on_aw"
    assert action["noise_control_options"].split(",") == [
        "noise_control_off_on", "noise_control_off_on_aw", "noise_control_on_aw", "noise_control_off_aw",
    ]

    replies[read] = [HuaweiSppPackage(b"\x2b\x19", reported_modes).to_bytes()]
    if error is None:
        await driver.set_property("action", "noise_control_left", "noise_control_on_aw")
    else:
        with pytest.raises(OfbDriverError, match=error):
            await driver.set_property("action", "noise_control_left", "noise_control_on_aw")

    assert await driver.get_property("action", "noise_control_left") == expected
    assert [frame for direction, frame in driver.package_log if direction == "send"] == [write, read]
