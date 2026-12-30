"""Tests for HUAWEI FreeBuds SE 5 MAX driver

Verified on hardware: model BTFT0026K, submodel BTFT0026-00017D, FW 1.9.0.239.
"""

import pytest

from openfreebuds.driver.huawei.driver.per_model.buds_se_5_max import OfbDriverHuaweiSe5Max
from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler import OfnHuaweiSoundQualityPreferenceHandler


def test_driver_creation():
    d = OfbDriverHuaweiSe5Max("00:11:22:33:44:55")
    assert d._spp_service_port == 1

    handler_ids = [h.handler_id for h in d.handlers]
    expected_handlers = [
        "drop_logs",
        "device_info",
        "tws_in_ear",
        "battery",
        "anc_global",
        "gesture_double",
        "gesture_triple",
        "gesture_long_split",
        "config_sound_quality",
        "config_eq",
        "low_latency",
        "dual_connect",
    ]
    for handler_id in expected_handlers:
        assert handler_id in handler_ids, f"Missing handler: {handler_id}"


def test_device_supported():
    from openfreebuds.driver import DEVICE_TO_DRIVER_MAP, is_device_supported

    assert "HUAWEI FreeBuds SE 5 MAX" in DEVICE_TO_DRIVER_MAP
    assert DEVICE_TO_DRIVER_MAP["HUAWEI FreeBuds SE 5 MAX"] == OfbDriverHuaweiSe5Max
    assert is_device_supported("HUAWEI FreeBuds SE 5 MAX") is True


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
