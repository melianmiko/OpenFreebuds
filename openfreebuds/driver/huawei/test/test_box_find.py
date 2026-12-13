from openfreebuds.driver.huawei.box_find import (
    BOX_ADV_SERVICE_UUID,
    INFO_COMMAND,
    INFO_PARAM_BOX_MAC,
    auth_succeeded,
    build_auth_rq,
    build_box_ring_rq,
    build_box_state_rq,
    build_salt_rq,
    decode_mac,
    derive_box_key,
    normalize_mac,
    parse_box_adv,
    parse_box_mac_info,
    parse_box_state,
)
from openfreebuds.driver.huawei.constants import FIND_EARBUD_STATE_RING, FIND_EARBUD_STATE_STOP
from openfreebuds.driver.huawei.package import HuaweiSppPackage


def test_salt_frame_matches_capture():
    assert build_salt_rq().to_bytes().hex(" ") == "5a 00 08 00 2b b4 01 01 31 05 00 33 7b"


def test_derived_key_matches_measured_vector():
    salt = bytes.fromhex("4b07dc2ae16d52ed44e2648a4f4c90b1")
    rand = bytes.fromhex("53c49716c2d2016dd5fd6aa92571ff29")
    assert derive_box_key(rand, salt).hex() == "3bb72928920d5d8007d9cf9563c9e8b0"


def test_auth_frame_matches_capture():
    salt = bytes.fromhex("4b07dc2ae16d52ed44e2648a4f4c90b1")
    rand = bytes.fromhex("53c49716c2d2016dd5fd6aa92571ff29")
    expected = (
        "5a 00 28 00 2b b4 01 01 31 06 20 "
        "53 c4 97 16 c2 d2 01 6d d5 fd 6a a9 25 71 ff 29 "
        "3b b7 29 28 92 0d 5d 80 07 d9 cf 95 63 c9 e8 b0 "
        "33 80"
    )
    assert build_auth_rq(rand, salt).to_bytes().hex(" ") == expected


def test_auth_reply_parsing():
    reply = HuaweiSppPackage.from_bytes(bytes.fromhex("5a0009002bb40101310701015f05"))
    assert auth_succeeded(reply)
    failed = HuaweiSppPackage.change_rq(b"\x2b\xb4", [(1, b"1"), (7, b"\x01\x00")])
    assert not auth_succeeded(failed)


def test_box_ring_frames_match_capture():
    assert build_box_ring_rq(FIND_EARBUD_STATE_RING).to_bytes().hex(" ") == \
        "5a 00 07 00 2b 5d 01 02 03 00 3a 30"
    assert build_box_ring_rq(FIND_EARBUD_STATE_STOP).to_bytes().hex(" ") == \
        "5a 00 07 00 2b 5d 01 02 03 01 2a 11"
    assert build_box_state_rq().to_bytes().hex(" ") == \
        "5a 00 06 00 2b 5e 01 01 03 45 d2"


def test_box_state_parsing():
    ringing = HuaweiSppPackage.from_bytes(bytes.fromhex(
        "5a 00 0a 00 2b 5e 01 01 03 02 02 03 00 fc bf"))
    idle = HuaweiSppPackage.from_bytes(bytes.fromhex(
        "5a 00 0a 00 2b 5e 01 01 03 02 02 03 01 ec 9e"))
    ack = HuaweiSppPackage.from_bytes(bytes.fromhex(
        "5a 00 07 00 2b 5d 02 02 03 00 a1 ec"))
    assert parse_box_state(ringing) == FIND_EARBUD_STATE_RING
    assert parse_box_state(idle) == FIND_EARBUD_STATE_STOP
    assert parse_box_state(ack) is None


def test_box_advertisement_parsing_from_real_capture():
    payload = bytes.fromhex("00 14 00 01 06 c0 e5 79 45 6c 95 02 01 42")
    box = parse_box_adv(payload, "C0:E5:79:1B:E6:82")
    assert box is not None
    assert box.earbud_mac == "C0:E5:79:45:6C:95"
    assert box.battery_level == 1
    assert not box.left_in_box
    assert not box.right_in_box
    assert box.address == "C0:E5:79:1B:E6:82"
    assert normalize_mac(box.earbud_mac) == "C0E579456C95"


def test_box_advertisement_with_earbuds_in_case():
    payload = bytes.fromhex("00 14 00 01 06 c0 e5 79 45 6c 95 02 01 7e")
    box = parse_box_adv(payload)
    assert box is not None
    assert box.battery_level == 7
    assert box.left_in_box
    assert box.right_in_box


def test_box_advertisement_ignores_other_devices():
    payload = bytes.fromhex("01 02 03 df 0c 01 00 01 67 05 03 8b ab 56 52 f2 98 6e 14")
    assert parse_box_adv(payload) is None
    assert BOX_ADV_SERVICE_UUID.endswith("fdee-0000-1000-8000-00805f9b34fb")


def test_box_mac_from_device_info_is_byte_reversed():
    """Measured FreeClip 2: param 27 = 82 e6 1b 79 e5 c0 for case C0:E5:79:1B:E6:82."""
    package = HuaweiSppPackage.change_rq(
        INFO_COMMAND, [(INFO_PARAM_BOX_MAC, bytes.fromhex("82 e6 1b 79 e5 c0"))])
    assert parse_box_mac_info(package) == "C0:E5:79:1B:E6:82"
    assert decode_mac(bytes.fromhex("95 6c 45 79 e5 c0")) == "C0:E5:79:45:6C:95"
    assert decode_mac(b"\x01\x02") is None
    assert parse_box_mac_info(None) is None
