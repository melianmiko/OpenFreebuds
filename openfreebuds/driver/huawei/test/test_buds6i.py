"""Tests for HUAWEI FreeBuds 6i driver."""

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model.buds_6i import OfbDriverHuawei6I
from openfreebuds.driver.huawei.handler import OfbHuaweiAncHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage


def test_anc_handler_enables_voice_boost():
    driver = OfbDriverHuawei6I("")
    anc = [h for h in driver.handlers if isinstance(h, OfbHuaweiAncHandler)][0]
    assert anc.w_voice_boost is True


@pytest.mark.asyncio
async def test_anc_awareness_voice_boost():
    get_anc = HuaweiSppPackage.read_rq(b"\x2b\x2a", [1, 2]).to_bytes()
    resp_awareness_normal = bytes.fromhex("5a0007002b2a010202025311")
    resp_awareness_voice = bytes.fromhex("5a0007002b2a010201020642")
    set_voice_boost = bytes.fromhex("5a0007002b0401020201a46e")
    resp_set = bytes.fromhex("5a0006002b040201003171")

    anc = [h for h in OfbDriverHuawei6I("").handlers if isinstance(h, OfbHuaweiAncHandler)][0]
    model = {get_anc: [resp_awareness_normal]}
    driver = FbDriverHuaweiGenericFixture(handlers=[anc], package_response_model=model)
    await driver.start()

    assert await driver.get_property("anc", "mode") == "awareness"
    assert await driver.get_property("anc", "level") == "normal"
    assert await driver.get_property("anc", "level_options") == "voice_boost,normal"

    model[set_voice_boost] = [resp_set]
    model[get_anc] = [resp_awareness_voice]
    driver.package_log = []
    await driver.set_property("anc", "level", "voice_boost")
    assert driver.package_log[0] == ("send", set_voice_boost)
    assert await driver.get_property("anc", "level") == "voice_boost"
