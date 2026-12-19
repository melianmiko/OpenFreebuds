"""Tests for HUAWEI FreeBuds 7 driver

Protocol based on the HuaweiPods-ColorOS FreeBuds 7 adaptation notes:
  product id 000174, code name ZAB1.
"""

import pytest

from openfreebuds.driver.huawei.driver.per_model.buds_7 import OfbDriverHuawei7
from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler import OfnHuaweiSoundQualityPreferenceHandler, \
    OfbHuaweiActionTripleTapHandler, OfbHuaweiPinchGestureHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage


def test_driver_creation():
    d = OfbDriverHuawei7("00:11:22:33:44:55")
    assert d._spp_service_port == 1

    handler_ids = [h.handler_id for h in d.handlers]
    expected_handlers = [
        "device_info",
        "battery",
        "anc_global",
        "config_sound_quality",
        "config_eq",
        "low_latency",
        "tws_in_ear",
        "gesture_double",
        "gesture_triple",
        "gesture_long_split",
        "gesture_swipe",
        "tws_auto_pause",
        "voice_language",
        "dual_connect",
    ]
    for handler_id in expected_handlers:
        assert handler_id in handler_ids, f"Missing handler: {handler_id}"


def test_device_supported():
    from openfreebuds.driver import DEVICE_TO_DRIVER_MAP, is_device_supported

    assert "HUAWEI FreeBuds 7" in DEVICE_TO_DRIVER_MAP
    assert DEVICE_TO_DRIVER_MAP["HUAWEI FreeBuds 7"] == OfbDriverHuawei7
    assert is_device_supported("HUAWEI FreeBuds 7") is True


@pytest.mark.asyncio
async def test_sound_quality_preference_frame():
    """Enabling 'prefer sound quality' must send the documented 2BA2 frame."""
    read_rq = bytes.fromhex("5a0005002ba30100e7b5")
    read_resp = bytes.fromhex("5a0006002ba30201008a2a")
    write_rq = bytes.fromhex("5a0006002ba2010101b5ef")
    write_resp = bytes.fromhex("5a0006002ba2020101ecbf")

    driver = FbDriverHuaweiGenericFixture(
        handlers=[OfnHuaweiSoundQualityPreferenceHandler()],
        package_response_model={
            read_rq: [read_resp],
            write_rq: [write_resp],
        },
    )

    await driver.start()
    assert await driver.get_property("sound", "quality_preference") == "sqp_connectivity"

    await driver.set_property("sound", "quality_preference", "sqp_quality")

    sent = [data for kind, data in driver.package_log if kind == "send"]
    assert write_rq in sent, "expected 2BA2 quality-preference frame to be sent"


@pytest.mark.asyncio
async def test_triple_tap_hides_unknown_codes():
    """Device reports extra codes; only official actions must be exposed."""
    read_rq = HuaweiSppPackage.read_rq(b"\x01\x26", [1, 2]).to_bytes()
    resp = HuaweiSppPackage(b"\x01\x26", [
        (1, b"\x02"),
        (2, b"\x02"),
        (3, bytes([2, 4, 5, 6, 7, 0xFF])),
    ]).to_bytes()

    driver = FbDriverHuaweiGenericFixture(
        handlers=[OfbHuaweiActionTripleTapHandler(w_known_only=True)],
        package_response_model={read_rq: [resp]},
    )

    await driver.start()
    assert await driver.get_property("action", "triple_tap_options") == \
        "tap_action_next,tap_action_prev,tap_action_off"


@pytest.mark.asyncio
async def test_pinch_disable_frame():
    """Pinch disable must send the exact frame captured from Huawei AI Life."""
    driver = FbDriverHuaweiGenericFixture(
        handlers=[OfbHuaweiPinchGestureHandler()],
        package_response_model={},
    )
    await driver.start()
    await driver.set_property("action", "pinch_next", "pinch_disabled")

    sent = [d for kind, d in driver.package_log if kind == "send"]
    assert any(d.hex() == "5a000f002b920101010201020301ff0401ff28be" for d in sent), \
        [d.hex() for d in sent]
