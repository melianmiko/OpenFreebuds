"""HUAWEI charging-case find protocol (0xFDEE advertisement + 0x2BB4 auth + 0x2B5D ring).

Measured 2026-12-13 on FreeClip 2 and its charging case:
- the case is an independent BLE peripheral (service ``ed435019-...``, TX ``1bba0371-...``,
  RX ``1bba0372-...``); it does not relay commands through the earbuds;
- the 16-byte salt comes from the earbuds over the existing SPP session (0x2BB4 tag 5);
- before any business command the case must be authenticated with a 10-round
  HMAC-SHA256 challenge (0x2BB4 tag 6), otherwise writes are accepted silently
  but never answered;
- 0x2B5D/0x2B5E use the same frame layout as SPP, only with ``SIDE_BOX`` = 3.
"""
import hashlib
import hmac
from dataclasses import dataclass

from openfreebuds.driver.huawei.constants import (
    CMD_FIND_AUTH,
    CMD_FIND_EARBUD_SET,
    CMD_FIND_EARBUD_STATE,
    FIND_EARBUD_SIDE_BOX,
    FIND_EARBUD_STATE_RING,
)
from openfreebuds.driver.huawei.package import HuaweiSppPackage

BOX_ADV_SERVICE_UUID = "0000fdee-0000-1000-8000-00805f9b34fb"
BOX_SERVICE_UUID = "ed435019-376d-484f-9c10-2b1d3876c58e"
BOX_TX_UUID = "1bba0371-41e6-4798-803d-34630bb3073d"
BOX_RX_UUID = "1bba0372-41e6-4798-803d-34630bb3073e"

# 0xFDEE TLV tags
_ADV_TAG_EARBUD_MAC = 1
_ADV_TAG_FLAGS = 2

BOX_BATTERY_MAX = 7

INFO_COMMAND = b"\x01\x07"
INFO_PARAM_BOX_MAC = 27

_AUTH_ITERATIONS = 10
_AUTH_OUT_LEN = 16
_AUTH_PARAM_RAND = 6
_AUTH_PARAM_RESULT = 7

_STATE_PARAM = 2


@dataclass(frozen=True)
class BoxAdvertisement:
    address: str
    earbud_mac: str
    battery_level: int
    left_in_box: bool
    right_in_box: bool
    flags: int


def _hmac_sha256(key: bytes, message: bytes) -> bytes:
    return hmac.new(key, message, hashlib.sha256).digest()


def derive_box_key(rand: bytes, salt: bytes) -> bytes:
    """Derive the 16-byte challenge answer: X = HMAC(rand, salt || 00000001), then 9 chained XOR rounds."""
    if len(rand) != 16 or len(salt) != 16:
        raise ValueError("rand and salt must be 16 bytes")

    current = _hmac_sha256(rand, salt + b"\x00\x00\x00\x01")
    acc = bytearray(current)
    for _ in range(_AUTH_ITERATIONS - 1):
        current = _hmac_sha256(rand, current)
        for index in range(len(acc)):
            acc[index] ^= current[index]
    return bytes(acc[:_AUTH_OUT_LEN])


def build_salt_rq() -> HuaweiSppPackage:
    """Build the SPP salt request: 2b b4 01 01 31 05 00."""
    return HuaweiSppPackage.change_rq(CMD_FIND_AUTH, [(1, b"1"), (5, b"")])


def build_auth_rq(rand: bytes, salt: bytes) -> HuaweiSppPackage:
    """Build the case challenge: 2b b4 01 01 31 06 20 <rand16> <derived16>."""
    return HuaweiSppPackage.change_rq(CMD_FIND_AUTH, [
        (1, b"1"),
        (_AUTH_PARAM_RAND, rand + derive_box_key(rand, salt)),
    ])


def build_box_ring_rq(state: int = FIND_EARBUD_STATE_RING) -> HuaweiSppPackage:
    """Build the case ring/stop request: 2b 5d 01 02 03 <state>."""
    return HuaweiSppPackage.change_rq(CMD_FIND_EARBUD_SET, [
        (1, bytes([FIND_EARBUD_SIDE_BOX, state])),
    ])


def build_box_state_rq() -> HuaweiSppPackage:
    """Build the case state query: 2b 5e 01 01 03."""
    return HuaweiSppPackage.change_rq(CMD_FIND_EARBUD_STATE, [
        (1, bytes([FIND_EARBUD_SIDE_BOX])),
    ])


def auth_succeeded(pkg: HuaweiSppPackage | None) -> bool:
    """0x2BB4 reply tag 7 carries ``01`` on success (measured 2026-12-13)."""
    if pkg is None or pkg.command_id != CMD_FIND_AUTH:
        return False
    value = pkg.find_param(_AUTH_PARAM_RESULT)
    return len(value) >= 1 and value[-1] == 1


def parse_box_state(pkg: HuaweiSppPackage | None) -> int | None:
    """Parse 2b 5e ... 02 02 03 <state>; 0 = ringing, 1 = idle. 0x2B5D ACKs are not states."""
    if pkg is None or pkg.command_id != CMD_FIND_EARBUD_STATE:
        return None
    value = pkg.find_param(_STATE_PARAM)
    if len(value) < 2 or value[0] != FIND_EARBUD_SIDE_BOX:
        return None
    return value[1]


def normalize_mac(value: str) -> str:
    return value.replace(":", "").replace("-", "").upper()


def decode_mac(value: bytes) -> str | None:
    """Convert a 6-byte little-endian MAC from device info into ``AA:BB:...`` form.

    Measured on FreeClip 2: info param 27 is ``82 e6 1b 79 e5 c0`` for the case
    ``C0:E5:79:1B:E6:82``; the official helper (``utils/m.h``) reverses the six
    bytes before formatting. Param 32 (earbud MAC) uses the same order.
    """
    if len(value) != 6:
        return None
    return ":".join(f"{part:02X}" for part in reversed(value))


def parse_box_mac_info(pkg: HuaweiSppPackage | None) -> str | None:
    """Read the charging-case MAC from a ``0x0107`` device-info response."""
    if pkg is None or pkg.command_id != INFO_COMMAND:
        return None
    return decode_mac(pkg.find_param(INFO_PARAM_BOX_MAC))


def parse_box_adv(payload: bytes, address: str = "") -> BoxAdvertisement | None:
    """Parse the 0xFDEE service data of a charging case.

    Observed payload: ``00 14 00 | 01 06 <paired earbud mac> | 02 01 <flags>``.
    The leading ``00 14`` is a malformed TLV (tag 0, length 20) that the official
    parser skips byte by byte; the generic scan below reproduces that behaviour.
    """
    tlvs: dict[int, bytes] = {}
    position = 0
    while position + 2 <= len(payload):
        tag = payload[position]
        length = payload[position + 1]
        if position + 2 + length > len(payload):
            position += 1
            continue
        tlvs.setdefault(tag, payload[position + 2:position + 2 + length])
        position += 2 + length

    earbud_mac = tlvs.get(_ADV_TAG_EARBUD_MAC, b"")
    flags = tlvs.get(_ADV_TAG_FLAGS, b"")
    if len(earbud_mac) != 6 or not flags:
        return None

    raw = flags[0]
    return BoxAdvertisement(
        address=address,
        earbud_mac=":".join(f"{part:02X}" for part in earbud_mac),
        battery_level=(raw & 0x0E) >> 1,
        left_in_box=bool(raw & 0x10),
        right_in_box=bool(raw & 0x20),
        flags=raw,
    )
