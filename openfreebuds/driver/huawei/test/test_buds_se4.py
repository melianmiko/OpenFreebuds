"""Tests for HUAWEI FreeBuds SE 4 ANC driver

Frames captured from a real device with a separate macOS client:
  - Model: BTFT0026
  - Firmware: 1.9.0.199
  - SPP port 1
"""

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model import OfbDriverHuaweiSe4
from openfreebuds.driver.huawei.package import HuaweiSppPackage


def se4_handler(handler_id):
    for handler in OfbDriverHuaweiSe4("").handlers:
        if handler.handler_id == handler_id:
            return handler
    raise KeyError(handler_id)


async def create_driver(handler_id, model):
    driver = FbDriverHuaweiGenericFixture(
        handlers=[se4_handler(handler_id)],
        package_response_model={bytes.fromhex(k): [bytes.fromhex(v) for v in vs] for k, vs in model.items()},
    )
    await driver.start()
    return driver


@pytest.mark.asyncio
async def test_battery():
    get_battery = "5a0009000108010002000300fbb9"
    # Param 5 is the in-case flag (left, right), see #159. Params 4 and 6 are unknown
    resp_battery = "5a001b000108010164020364645403030000000402140a0502000006010aa8e1"
    push_battery = "5a001b000127010162020362645403030000000402140a0502000006010ac257"

    driver = await create_driver("battery", {get_battery: [resp_battery]})
    props = await driver.get_property("battery", None)
    assert props["global"] == 100
    assert props["left"] == 100
    assert props["right"] == 100
    assert props["case"] == 84
    assert props["is_charging"] == "false"

    # Sent by the device right after the channel opens
    await driver._handle_raw_pkg(bytes.fromhex(push_battery))
    props = await driver.get_property("battery", None)
    assert props["global"] == 98
    assert props["left"] == 98


@pytest.mark.asyncio
async def test_anc():
    get_anc = "5a0007002b2a010002001d33"
    resp_cancel_dynamic = "5a0007002b2a010203015043"
    resp_cancel_comfort = "5a0007002b2a010201013621"
    resp_awareness = "5a0007002b2a010202025311"
    set_awareness = "5a0007002b04010202ffaabf"
    set_cancel_comfort = "5a0007002b0401020101f13d"
    set_cancel_dynamic = "5a0007002b0401020103d17f"
    resp_set = "5a0006002b040201003171"
    push_off = "5a0007002b2a010200001531"
    # Not handled by this profile. Pushed before the 2b04 ack when cancellation stays on
    push_2bb4 = "5a0009002bb401011d020100dca8"

    driver = await create_driver("anc_global", {
        get_anc: [resp_cancel_dynamic],
        set_awareness: [resp_set],
        set_cancel_comfort: [push_2bb4, resp_cancel_dynamic, resp_set],
        set_cancel_dynamic: [push_2bb4, resp_cancel_comfort, resp_set],
    })
    assert await driver.get_property("anc", "mode") == "cancellation"
    assert await driver.get_property("anc", "level") == "dynamic"
    assert await driver.get_property("anc", "level_options") == "comfort,normal,ultra,dynamic"

    driver.package_response_model[bytes.fromhex(get_anc)] = [bytes.fromhex(resp_cancel_comfort)]
    driver.package_log = []
    await driver.set_property("anc", "level", "comfort")
    assert driver.package_log[0] == ("send", bytes.fromhex(set_cancel_comfort))
    assert await driver.get_property("anc", "level") == "comfort"

    driver.package_response_model[bytes.fromhex(get_anc)] = [bytes.fromhex(resp_cancel_dynamic)]
    await driver.set_property("anc", "level", "dynamic")
    assert await driver.get_property("anc", "level") == "dynamic"

    driver.package_response_model[bytes.fromhex(get_anc)] = [bytes.fromhex(resp_awareness)]
    driver.package_log = []
    await driver.set_property("anc", "mode", "awareness")
    assert driver.package_log[0] == ("send", bytes.fromhex(set_awareness))
    assert await driver.get_property("anc", "mode") == "awareness"
    assert await driver.get_property("anc", "level") == "normal"
    assert await driver.get_property("anc", "level_options") == "voice_boost,normal"

    # Pushed when both buds are put in the case
    await driver._handle_raw_pkg(bytes.fromhex(push_off))
    assert await driver.get_property("anc", "mode") == "normal"
    assert await driver.get_property("anc", "level") is None


@pytest.mark.asyncio
async def test_double_tap():
    get_double_tap = "5a000700012001000200e897"
    resp_double_tap = "5a0015000120010101020101030400010207040100050100d3d3"
    set_left_assistant = "5a000600011f0101002383"
    set_in_call_off = "5a000600011f0401ffd683"
    resp_set_left = "5a000600011f0301004de3"

    driver = await create_driver("gesture_double", {
        get_double_tap: [resp_double_tap],
        set_left_assistant: [resp_set_left],
        set_in_call_off: [resp_set_left],
    })
    assert await driver.get_property("action", "double_tap_left") == "tap_action_pause"
    assert await driver.get_property("action", "double_tap_right") == "tap_action_pause"
    assert await driver.get_property("action", "double_tap_in_call") == "tap_action_answer"
    # No "off" for double tap on this model
    assert await driver.get_property("action", "double_tap_options") == \
           "tap_action_assistant,tap_action_pause,tap_action_next,tap_action_prev"

    driver.package_log = []
    await driver.set_property("action", "double_tap_left", "tap_action_assistant")
    assert driver.package_log[0] == ("send", bytes.fromhex(set_left_assistant))
    assert driver.package_log[1] == ("recv", bytes.fromhex(resp_set_left))

    driver.package_log = []
    await driver.set_property("action", "double_tap_in_call", "tap_action_off")
    assert driver.package_log[0] == ("send", bytes.fromhex(set_in_call_off))


@pytest.mark.asyncio
async def test_triple_tap():
    get_triple_tap = "5a0007000126010002002512"
    resp_triple_tap = "5a000e00012601010702010203030207ff372b"
    set_left_next = "5a00060001250101024783"
    resp_set_left = "5a000600012503010009a1"

    driver = await create_driver("gesture_triple", {
        get_triple_tap: [resp_triple_tap],
        set_left_next: [resp_set_left],
    })
    assert await driver.get_property("action", "triple_tap_left") == "tap_action_prev"
    assert await driver.get_property("action", "triple_tap_right") == "tap_action_next"
    assert await driver.get_property("action", "triple_tap_options") == \
           "tap_action_next,tap_action_prev,tap_action_off"

    driver.package_log = []
    await driver.set_property("action", "triple_tap_left", "tap_action_next")
    assert driver.package_log[0] == ("send", bytes.fromhex(set_left_next))
    assert driver.package_log[1] == ("recv", bytes.fromhex(resp_set_left))


@pytest.mark.asyncio
async def test_long_tap():
    get_long_tap = "5a0007002b170100020030a7"
    resp_long_tap = "5a001a002b1701010a02010a0305000a1213ff0401ff0501ff060200fff9b1"
    get_anc_cycle = "5a0007002b1901000200ff0f"
    resp_anc_cycle_3 = "5a0015002b19010103020103030a0102030405060708090a9002"
    resp_anc_cycle_1 = "5a0015002b19010101020101030a0102030405060708090a5aad"
    set_left_assistant = "5a0006002b160101009eee"
    resp_set_left = "5a0006002b16030100f08e"
    set_anc_cycle = "5a0006002b180101012c95"
    resp_set_anc_cycle = "5a0006002b1803010052d4"

    driver = await create_driver("gesture_long_split", {
        get_long_tap: [resp_long_tap],
        get_anc_cycle: [resp_anc_cycle_3],
        set_left_assistant: [resp_set_left],
        set_anc_cycle: [resp_set_anc_cycle],
    })
    assert await driver.get_property("action", "long_tap_left") == "tap_action_switch_anc"
    assert await driver.get_property("action", "long_tap_right") == "tap_action_switch_anc"
    assert await driver.get_property("action", "noise_control_left") == "noise_control_on_aw"

    driver.package_log = []
    await driver.set_property("action", "long_tap_left", "tap_action_assistant")
    assert driver.package_log[0] == ("send", bytes.fromhex(set_left_assistant))
    assert await driver.get_property("action", "long_tap_left") == "tap_action_assistant"

    # The ANC cycle is one setting for both earbuds: writing param 1 changes both
    driver.package_log = []
    await driver.set_property("action", "noise_control_left", "noise_control_off_on")
    assert driver.package_log[0] == ("send", bytes.fromhex(set_anc_cycle))
    driver.package_response_model[bytes.fromhex(get_anc_cycle)] = [bytes.fromhex(resp_anc_cycle_1)]
    await driver.send_package(HuaweiSppPackage.from_bytes(bytes.fromhex(get_anc_cycle)))
    assert await driver.get_property("action", "noise_control_left") == "noise_control_off_on"
    assert await driver.get_property("action", "noise_control_right") == "noise_control_off_on"


@pytest.mark.asyncio
async def test_equalizer():
    get_eq = "5a0013002b4a01000200030004000500060007000800e90c"
    resp_eq_custom = ("5a0061002b4a01010102016403040102030904010105010a060aece71414ecd8e7e7f1e7"
                      "07184d7920736f756e64206566666563742031000000000000000824640aece71414ecd8"
                      "e7e7f1e74d7920736f756e64206566666563742031000000000000006ee3")
    resp_eq_default = ("5a0038002b4a0101010201010304010203090401010824640aece71414ecd8e7e7f1e7"
                       "4d7920736f756e64206566666563742031000000000000007529")
    set_default = "5a0006002b490101012f1a"
    set_custom = ("5a002b002b4901016402010a030aece71414ecd8e7e7f1e7"
                  "04114d7920736f756e64206566666563742031050101e71a")
    resp_set = "5a0009002b497f04000186a0b3c6"

    driver = await create_driver("config_eq", {
        get_eq: [resp_eq_custom],
        set_default: [resp_set],
        set_custom: [resp_eq_default, resp_set],
    })
    # Preset 100 is stored on the device and keeps its own name
    assert await driver.get_property("sound", "equalizer_preset") == "My sound effect 1"
    assert await driver.get_property("sound", "equalizer_rows") == "[-20, -25, 20, 20, -20, -40, -25, -25, -15, -25]"
    options = (await driver.get_property("sound", "equalizer_preset_options")).split(",")
    assert options[:4] == ["equalizer_preset_default", "equalizer_preset_hardbass",
                           "equalizer_preset_treble", "equalizer_preset_voices"]
    assert options[-1] == "My sound effect 1"

    driver.package_response_model[bytes.fromhex(get_eq)] = [bytes.fromhex(resp_eq_default)]
    driver.package_log = []
    await driver.set_property("sound", "equalizer_preset", "equalizer_preset_default")
    assert driver.package_log[0] == ("send", bytes.fromhex(set_default))
    assert await driver.get_property("sound", "equalizer_preset") == "equalizer_preset_default"
    assert await driver.get_property("sound", "equalizer_rows") is None

    # A custom preset is selected by writing its full record back
    driver.package_response_model[bytes.fromhex(get_eq)] = [bytes.fromhex(resp_eq_custom)]
    driver.package_log = []
    await driver.set_property("sound", "equalizer_preset", "My sound effect 1")
    assert driver.package_log[0] == ("send", bytes.fromhex(set_custom))
    assert await driver.get_property("sound", "equalizer_preset") == "My sound effect 1"


@pytest.mark.asyncio
async def test_low_latency():
    get_low_latency = "5a0005002b6c0200b820"
    resp_off = "5a0006002b6c020100ed60"
    resp_on = "5a0006002b6c020101fd41"
    set_on = "5a0006002b6c010101a411"
    resp_set = "5a0009002b6c7f04000186a0a497"

    driver = await create_driver("low_latency", {
        get_low_latency: [resp_off],
        set_on: [resp_set],
    })
    assert await driver.get_property("config", "low_latency") == "false"

    driver.package_response_model[bytes.fromhex(get_low_latency)] = [bytes.fromhex(resp_on)]
    await driver.set_property("config", "low_latency", "true")
    assert await driver.get_property("config", "low_latency") == "true"
