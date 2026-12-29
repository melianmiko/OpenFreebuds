from openfreebuds.driver.constants import DEVICE_TO_DRIVER_MAP


def test_freeclip_has_no_noise_control_handlers():
    driver = DEVICE_TO_DRIVER_MAP["HUAWEI FreeClip"]("00:11:22:33:44:55")
    handler_ids = [handler.handler_id for handler in driver.handlers]

    assert "anc_global" not in handler_ids
    assert "gesture_long_split" not in handler_ids
    assert "gesture_double" in handler_ids
    assert "gesture_swipe" in handler_ids
