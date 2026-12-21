from unittest.mock import AsyncMock

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model.honor_earbuds_x10_pro import OfbDriverHonorEarbudsX10Pro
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
    assert await driver.get_property("sound", "spatial_audio_mode_options") == "off,fixed"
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
async def test_honor_awareness_level_is_independent_of_cancellation():
    driver = OfbDriverHonorEarbudsX10Pro("")
    anc, settings = [h for h in driver.handlers if h.handler_id in ("anc_global", "honor_properties")]
    anc.driver = settings.driver = driver
    driver._add_set_property_handler(settings)
    await settings._publish("sound", "awareness_mode", 0)
    await anc.on_package(HuaweiSppPackage(b"\x2b\x2a", [(1, b"\xff\x02")]))
    assert await driver.get_property("anc", "level") == "normal"
    driver.send_package = AsyncMock(return_value=HuaweiSppPackage(b"\x01\x39", [(127, bytes.fromhex("000186a0"))]))
    settings._read = AsyncMock(return_value=1)
    await anc.set_property("anc", "level", "voice_boost")
    settings._read.assert_awaited_once_with(3, 6)
    assert await driver.get_property("anc", "level") == "voice_boost"
    await anc.on_package(HuaweiSppPackage(b"\x2b\x2a", [(1, b"\x02\x01")]))
    await settings._publish("sound", "awareness_mode", 0)
    assert await driver.get_property("anc", "level") == "ultra"


@pytest.mark.asyncio
async def test_honor_cycle_writes_and_checks_both_earbuds():
    cycle = next(h for h in OfbDriverHonorEarbudsX10Pro("").handlers if h.handler_id == "gesture_long_split")
    read = HuaweiSppPackage.read_rq(b"\x2b\x19", [1, 2]).to_bytes()
    write = HuaweiSppPackage(b"\x2b\x18", [(1, 3), (2, 3)]).to_bytes()
    responses = {
        read: [HuaweiSppPackage(b"\x2b\x19", [(1, 2), (2, 2)]).to_bytes()],
        write: [HuaweiSppPackage(b"\x2b\x18").to_bytes()],
    }
    driver = FbDriverHuaweiGenericFixture([cycle], responses)
    await driver.start()
    assert await driver.get_property("action", "noise_control_left") == "noise_control_off_on_aw"
    responses[read] = [HuaweiSppPackage(b"\x2b\x19", [(1, 3), (2, 3)]).to_bytes()]
    await driver.set_property("action", "noise_control_left", "noise_control_on_aw")
    assert driver.package_log[0] == ("send", write)
    responses[read] = [HuaweiSppPackage(b"\x2b\x19", [(1, 3), (2, 2)]).to_bytes()]
    with pytest.raises(OfbDriverError):
        await driver.set_property("action", "noise_control_left", "noise_control_on_aw")
    assert await driver.get_property("action", "noise_control_left") == ""
