"""Tests for HONOR Earbuds 3 Pro driver

Frames recorded between HONOR AI Space and a real device:
  - Model: IRO-T10
  - Firmware: 6.0.0.178(T82)
  - SPP port 16

The paired devices list is built like the recorded one, with made-up names and IDs.
"""

import json

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model import OfbDriverHonorEarbuds3Pro
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError

READ_ANC = "5a0007002b2a010002001d33"
ANC_OFF = "5a0007002b2a010200001531"
ANC_AWARENESS = "5a0007002b2a010200023573"
ANC_COZY = "5a0007002b2a010200010510"
ANC_ULTRA = "5a0007002b2a010202016372"
ANC_INTELLIGENT = "5a0007002b2a010203015043"
ANC_WRITTEN = "5a0006002b040201003171"


async def create_driver(handler_id, model):
    handler = next(h for h in OfbDriverHonorEarbuds3Pro("").handlers if h.handler_id == handler_id)
    driver = FbDriverHuaweiGenericFixture([handler], {})
    driver.variable_tlv_commands = OfbDriverHonorEarbuds3Pro.variable_tlv_commands
    answer(driver, model)
    await driver.start()
    return driver


def answer(driver, model):
    for request, responses in model.items():
        driver.package_response_model[bytes.fromhex(request)] = [bytes.fromhex(r) for r in responses]


def sent(driver):
    return [data.hex() for direction, data in driver.package_log if direction == "send"]


@pytest.mark.asyncio
async def test_battery():
    driver = await create_driver("battery", {
        "5a0009000108010002000300fbb9": ["5a001000010801014b02034b4d4203030000003e20"],
    })
    assert await driver.get_property("battery", None) == {
        "global": 75, "left": 75, "right": 77, "case": 66, "is_charging": "false",
    }


@pytest.mark.asyncio
async def test_anc_keeps_the_level_across_modes():
    driver = await create_driver("anc_global", {
        READ_ANC: [ANC_ULTRA],
        "5a0007002b0401020002f26f": [ANC_WRITTEN],
        "5a0007002b0401020202940d": [ANC_WRITTEN],
        "5a0007002b0401020102c15e": [ANC_WRITTEN],
    })
    assert await driver.get_property("anc", "level") == "ultra"

    answer(driver, {READ_ANC: [ANC_OFF]})
    await driver.set_property("anc", "mode", "normal")
    assert sent(driver)[0] == "5a0007002b0401020002f26f"
    assert await driver.get_property("anc", "mode") == "normal"

    answer(driver, {READ_ANC: [ANC_AWARENESS]})
    driver.package_log = []
    await driver.set_property("anc", "mode", "awareness")
    assert sent(driver)[0] == "5a0007002b0401020202940d"

    answer(driver, {READ_ANC: [ANC_ULTRA]})
    driver.package_log = []
    await driver.set_property("anc", "mode", "cancellation")
    assert sent(driver)[0] == "5a0007002b0401020102c15e"
    assert await driver.get_property("anc", "level") == "ultra"


@pytest.mark.asyncio
async def test_anc_starts_with_dynamic_when_the_level_is_unknown():
    driver = await create_driver("anc_global", {
        READ_ANC: [ANC_OFF],
        "5a0007002b0401020103d17f": [ANC_INTELLIGENT, ANC_WRITTEN],
    })
    await driver.set_property("anc", "mode", "cancellation")
    assert sent(driver)[0] == "5a0007002b0401020103d17f"


@pytest.mark.asyncio
async def test_anc_levels():
    driver = await create_driver("anc_global", {
        READ_ANC: [ANC_COZY],
        "5a0007002b0401020101f13d": [ANC_WRITTEN],
    })
    assert await driver.get_property("anc", "level") == "comfort"
    assert await driver.get_property("anc", "level_options") == "comfort,normal,ultra,dynamic"

    answer(driver, {READ_ANC: ["5a0007002b2a010201013621"]})
    await driver.set_property("anc", "level", "normal")
    assert sent(driver)[0] == "5a0007002b0401020101f13d"
    assert await driver.get_property("anc", "level") == "normal"


@pytest.mark.asyncio
async def test_anc_rejected_write():
    rejected = HuaweiSppPackage(b"\x2b\x04", [(2, 3)]).to_bytes().hex()
    driver = await create_driver("anc_global", {
        READ_ANC: [ANC_OFF],
        "5a0007002b0401020103d17f": [rejected],
    })
    with pytest.raises(OfbDriverError):
        await driver.set_property("anc", "mode", "cancellation")
    assert await driver.get_property("anc", "mode") == "normal"
    with pytest.raises(OfbDriverError):
        await driver.set_property("anc", "level", "ultra")


@pytest.mark.asyncio
async def test_wear_state_needs_both_earbuds():
    def wear(left, right):
        return HuaweiSppPackage(b"\x2b\x25", [(1, left), (2, right)]).to_bytes().hex()

    read = "5a0007002b250100020078ca"
    driver = await create_driver("tws_in_ear", {read: [wear(1, 1)]})
    assert await driver.get_property("state", "in_ear") == "true"

    # The left one is taken out, then the right one reports itself again
    answer(driver, {read: [wear(0, 1)]})
    for notification in (HuaweiSppPackage(b"\x2b\x03", [(8, 0)]), HuaweiSppPackage(b"\x2b\x03", [(9, 1)])):
        await driver._handle_raw_pkg(notification.to_bytes())
        assert await driver.get_property("state", "in_ear") == "false"


@pytest.mark.asyncio
async def test_conversation_awareness():
    read = "5a0005002b68010031b3"
    set_on = "5a0006002b690101011854"
    driver = await create_driver("conversation_awareness", {
        read: ["5a0006002b680101007ec1"],
        set_on: ["5a0009002b697f04000186a0dd30", "5a0006002b6a0101018388"],
    })
    assert await driver.get_property("config", "conversation_awareness") == "false"

    answer(driver, {read: [HuaweiSppPackage(b"\x2b\x68", [(1, 1)]).to_bytes().hex()]})
    await driver.set_property("config", "conversation_awareness", "true")
    assert sent(driver)[0] == set_on
    assert await driver.get_property("config", "conversation_awareness") == "true"

    await driver._handle_raw_pkg(bytes.fromhex("5a0006002b6a01010093a9"))
    assert await driver.get_property("config", "conversation_awareness") == "false"


@pytest.mark.asyncio
async def test_double_tap():
    driver = await create_driver("gesture_double", {
        "5a000700012001000200e897": ["5a0010000120010101020101030501020700ff4bc5"],
        "5a000600011f0201025a91": ["5a000600011f0301026da1"],
    })
    assert await driver.get_property("action", "double_tap_left") == "tap_action_pause"
    assert await driver.get_property("action", "double_tap_options") == \
           "tap_action_pause,tap_action_next,tap_action_prev,tap_action_assistant,tap_action_off"
    await driver.set_property("action", "double_tap_right", "tap_action_next")
    assert sent(driver)[0] == "5a000600011f0201025a91"


@pytest.mark.asyncio
async def test_long_tap_is_shared_by_both_earbuds():
    read_action = "5a0007002b170100020030a7"
    read_cycle = "5a0007002b1901000200ff0f"
    set_action = "5a0009002b1601010a0201ff2d3e"
    set_cycle = "5a0009002b18010103020103c252"
    driver = await create_driver("gesture_long_split", {
        read_action: ["5a0016002b170101ff0201ff030b000102030405060708090afcc8"],
        read_cycle: ["5a0015002b19010102020102030a0102030405060708090a7d45"],
        set_action: ["5a0006002b16030100f08e"],
        set_cycle: ["5a0006002b1803010052d4"],
    })
    assert await driver.get_property("action", "long_tap_left") == "tap_action_off"
    assert await driver.get_property("action", "long_tap_right") is None
    assert await driver.get_property("action", "noise_control_left") == "noise_control_off_on_aw"

    answer(driver, {read_action: ["5a0016002b1701010a02010a030b000102030405060708090aa490"]})
    await driver.set_property("action", "long_tap_left", "tap_action_switch_anc")
    assert sent(driver)[0] == set_action

    driver.package_log = []
    with pytest.raises(OfbDriverError):
        await driver.set_property("action", "noise_control_left", "noise_control_on_aw")
    assert sent(driver)[0] == set_cycle


@pytest.mark.asyncio
async def test_dual_connect_does_not_offer_unpair():
    devices = (
        "5a00c6002b33018140023c030550686f6e6504030c025a0525101112131415161718191a1b1c1d1e1f202122232425262728292a2b2c2d2e2f"
        "50686f6e65060101070101080100023e03064c6170746f7004030c412a0526505152535455565758595a5b5c5d5e5f606162636465666768696a"
        "6b6c6d6e6f4c6170746f70060100070100080100024003074465736b746f70040304412a0527909192939495969798999a9b9c9d9e9fa0a1a2a3"
        "a4a5a6a7a8a9aaabacadaeaf4465736b746f7006010007010108010069e5"
    )
    phone = bytes(range(0x10, 0x30)) + b"Phone"
    driver = await create_driver("dual_connect", {
        "5a0005002b2e01009ebe": ["5a0006002b2e01010127e5"],
        HuaweiSppPackage(b"\x2b\x33", [(1, b"")]).to_bytes().hex(): [devices],
        HuaweiSppPackage(b"\x2b\x39", [(1, b"")]).to_bytes().hex(): [
            HuaweiSppPackage(b"\x2b\x39", [(1, phone)]).to_bytes().hex(),
        ],
    })
    assert await driver.get_property("dual_connect", "enabled") == "true"
    rows = json.loads(await driver.get_property("dual_connect", "devices")).values()
    assert [(row["name"], row["connected"]) for row in rows] == [("Phone", True), ("Laptop", False), ("Desktop", False)]
    assert not any(row["can_unpair"] for row in rows)
