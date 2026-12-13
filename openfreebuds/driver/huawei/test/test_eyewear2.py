"""HUAWEI Eyewear 2 (00014F / ZCA1 / Lafite) driver tests.

Protocol values come from the official 2.0.7.321 resources:

- assets/touchsetting/config_zca1.json: double tap, long press and swipe pages
- assets/headcontrol/config_zca1.json: nod/shake answer and reject
- assets/config/config_ZCA1.json: single battery, findHeadset=1, big volume,
  dual-connect menu entry
"""

import pytest

from openfreebuds.driver import DEVICE_TO_DRIVER_MAP
from openfreebuds.driver.huawei.constants import (
    CMD_DUAL_TAP_READ,
    CMD_DUAL_TAP_WRITE,
    CMD_LONG_TAP_SPLIT_READ_BASE,
    CMD_LONG_TAP_SPLIT_WRITE_BASE,
    CMD_SWIPE_READ,
    CMD_SWIPE_WRITE,
)
from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model.eyewear_2 import OfbDriverHuaweiEyewear2
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.driver.huawei.utils import crc16_xmodem


def _response(cmd: bytes, params: list[tuple[int, bytes | int]]) -> bytes:
    """Build a device response packet (recompute CRC)."""
    data = bytearray(HuaweiSppPackage.change_rq(cmd, params).to_bytes())
    data[-2:] = crc16_xmodem(data[:-2])
    return bytes(data)


def _driver() -> OfbDriverHuaweiEyewear2:
    return OfbDriverHuaweiEyewear2("00:11:22:33:44:55")


def _handler(driver: OfbDriverHuaweiEyewear2, handler_id: str):
    return next(h for h in driver.handlers if h.handler_id == handler_id)


def test_eyewear2_is_registered():
    assert DEVICE_TO_DRIVER_MAP["HUAWEI Eyewear 2"] is OfbDriverHuaweiEyewear2
    assert DEVICE_TO_DRIVER_MAP["Eyewear 2"] is OfbDriverHuaweiEyewear2


def test_eyewear2_handler_set():
    driver = _driver()
    assert driver._spp_service_port == 1
    handler_ids = [h.handler_id for h in driver.handlers]

    for handler_id in (
        "device_info",
        "battery",
        "tws_in_ear",
        "gesture_double",
        "gesture_long_split",
        "gesture_swipe",
        "dual_connect",
        "config_big_volume",
        "config_smart_call_volume",
        "config_head_control",
    ):
        assert handler_id in handler_ids, f"missing handler: {handler_id}"

    # No case, no ANC, no EQ on the glasses. Cervical-health probing is dormant:
    # the glasses answer 0x2B77 but never send posture frames.
    for handler_id in ("config_eq", "anc_global", "config_box_tone", "tws_auto_pause",
                       "config_cervical_health"):
        assert handler_id not in handler_ids


def test_eyewear2_per_side_battery_without_case():
    battery = _handler(_driver(), "battery")
    assert battery.w_tws is True
    assert battery.w_box is False


def test_eyewear2_has_no_find_earbud():
    """Official findHeadset=1 is the same unsupported class as FreeBuds Pro/Studio."""
    driver = _driver()
    driver._ensure_find_earbud_handler()
    assert driver.supports_find_earbud is False
    assert "find_earbud" not in [h.handler_id for h in driver.handlers]


@pytest.mark.asyncio
async def test_eyewear2_double_tap_protocol():
    main_rq = HuaweiSppPackage.read_rq(CMD_DUAL_TAP_READ, [1, 2]).to_bytes()
    call_rq = HuaweiSppPackage.change_rq_nowait(CMD_DUAL_TAP_READ, [(4, b"")]).to_bytes()
    main_resp = _response(CMD_DUAL_TAP_READ, [(1, b"\x01"), (2, b"\x00")])
    call_resp = _response(CMD_DUAL_TAP_READ, [(4, b"\x00")])
    set_left_off = HuaweiSppPackage.change_rq(CMD_DUAL_TAP_WRITE, [(1, -1)]).to_bytes()
    set_call_off = HuaweiSppPackage.change_rq(CMD_DUAL_TAP_WRITE, [(4, -1)]).to_bytes()
    ack = _response(CMD_DUAL_TAP_WRITE, [])

    driver = FbDriverHuaweiGenericFixture(
        handlers=[_handler(_driver(), "gesture_double")],
        package_response_model={
            main_rq: [main_resp],
            call_rq: [call_resp],
            set_left_off: [ack],
            set_call_off: [ack],
        },
    )

    await driver.start()
    assert await driver.get_property("action", "double_tap_left") == "tap_action_pause"
    assert await driver.get_property("action", "double_tap_right") == "tap_action_assistant"
    assert await driver.get_property("action", "double_tap_options") == \
        "tap_action_pause,tap_action_assistant,tap_action_off"
    assert await driver.get_property("action", "double_tap_in_call") == "tap_action_answer_end"
    assert await driver.get_property("action", "double_tap_in_call_options") == \
        "tap_action_answer_end,tap_action_off"

    driver.package_log = []
    await driver.set_property("action", "double_tap_left", "tap_action_off")
    assert driver.package_log[0] == ('send', set_left_off)
    assert await driver.get_property("action", "double_tap_left") == "tap_action_off"

    driver.package_log = []
    await driver.set_property("action", "double_tap_in_call", "tap_action_off")
    assert driver.package_log[0] == ('send', set_call_off)
    assert await driver.get_property("action", "double_tap_in_call") == "tap_action_off"


@pytest.mark.asyncio
async def test_eyewear2_long_press_protocol():
    read_rq = HuaweiSppPackage.read_rq(CMD_LONG_TAP_SPLIT_READ_BASE, [1, 2, 4]).to_bytes()
    read_resp = _response(CMD_LONG_TAP_SPLIT_READ_BASE, [
        (1, b"\x00"),
        (2, b"\x0f"),
        (4, b"\x00"),
    ])
    set_right_off = HuaweiSppPackage.change_rq(CMD_LONG_TAP_SPLIT_WRITE_BASE, [(2, -1)]).to_bytes()
    set_call_off = HuaweiSppPackage.change_rq(CMD_LONG_TAP_SPLIT_WRITE_BASE, [(4, -1)]).to_bytes()
    ack = _response(CMD_LONG_TAP_SPLIT_WRITE_BASE, [])

    driver = FbDriverHuaweiGenericFixture(
        handlers=[_handler(_driver(), "gesture_long_split")],
        package_response_model={
            read_rq: [read_resp],
            set_right_off: [ack],
            set_call_off: [ack],
        },
    )

    await driver.start()
    assert await driver.get_property("action", "long_tap_left") == "tap_action_assistant"
    assert await driver.get_property("action", "long_tap_right") == "tap_action_quick_play"
    assert await driver.get_property("action", "long_tap_options") == \
        "tap_action_assistant,tap_action_quick_play,tap_action_off"
    # Eyewear 2 uses p4 value 0 for "Reject call", not "Answer"
    assert await driver.get_property("action", "long_tap_in_call") == "tap_action_reject"
    assert await driver.get_property("action", "long_tap_in_call_options") == \
        "tap_action_reject,tap_action_off"

    driver.package_log = []
    await driver.set_property("action", "long_tap_right", "tap_action_off")
    assert driver.package_log[0] == ('send', set_right_off)

    driver.package_log = []
    await driver.set_property("action", "long_tap_in_call", "tap_action_off")
    assert driver.package_log[0] == ('send', set_call_off)


@pytest.mark.asyncio
async def test_eyewear2_swipe_unknown_side_is_not_clobbered():
    """Before any read-back the unknown temple mirrors the edited one, not "off"."""
    set_left_track = HuaweiSppPackage.change_rq(CMD_SWIPE_WRITE, [(1, 1), (2, 1)]).to_bytes()

    driver = FbDriverHuaweiGenericFixture(
        handlers=[_handler(_driver(), "gesture_swipe")],
        package_response_model={set_left_track: [_response(CMD_SWIPE_WRITE, [])]},
    )

    await driver.start()
    driver.package_log = []
    await driver.set_property("action", "swipe_gesture_left", "tap_action_next_prev")
    assert driver.package_log[0] == ('send', set_left_track)


@pytest.mark.asyncio
async def test_eyewear2_swipe_writes_both_ears():
    """The official App rewrites both temples in one packet: 2b 1e 01 01 L 02 01 R."""
    read_rq = HuaweiSppPackage.read_rq(CMD_SWIPE_READ, [1, 2]).to_bytes()
    read_resp = _response(CMD_SWIPE_READ, [(1, b"\x00"), (2, b"\x01")])
    set_left_track = HuaweiSppPackage.change_rq(CMD_SWIPE_WRITE, [(1, 1), (2, 1)]).to_bytes()
    set_right_off = HuaweiSppPackage.change_rq(CMD_SWIPE_WRITE, [(1, 1), (2, -1)]).to_bytes()
    ack = _response(CMD_SWIPE_WRITE, [])

    driver = FbDriverHuaweiGenericFixture(
        handlers=[_handler(_driver(), "gesture_swipe")],
        package_response_model={
            read_rq: [read_resp],
            set_left_track: [ack],
            set_right_off: [ack],
        },
    )

    await driver.start()
    assert await driver.get_property("action", "swipe_gesture_left") == "tap_action_change_volume"
    assert await driver.get_property("action", "swipe_gesture_right") == "tap_action_next_prev"
    assert await driver.get_property("action", "swipe_gesture_options") == \
        "tap_action_change_volume,tap_action_next_prev,tap_action_off"

    driver.package_log = []
    await driver.set_property("action", "swipe_gesture_left", "tap_action_next_prev")
    assert driver.package_log[0] == ('send', set_left_track)
    assert await driver.get_property("action", "swipe_gesture_left") == "tap_action_next_prev"

    driver.package_log = []
    await driver.set_property("action", "swipe_gesture_right", "tap_action_off")
    assert driver.package_log[0] == ('send', set_right_off)
    assert await driver.get_property("action", "swipe_gesture_right") == "tap_action_off"
