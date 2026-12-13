import asyncio

import pytest

from openfreebuds.driver.generic.ble_transport import OfbBleAdvertisement
from openfreebuds.driver.huawei.box_find import (
    BOX_ADV_SERVICE_UUID,
    INFO_COMMAND,
    INFO_PARAM_BOX_MAC,
)
from openfreebuds.driver.huawei.constants import (
    CMD_FIND_AUTH,
    CMD_FIND_EARBUD_SET,
    CMD_FIND_EARBUD_STATE,
)
from openfreebuds.driver.huawei.handler.find_box_ble import OfbHuaweiFindBoxHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage

EARBUD_MAC = "C0:E5:79:45:6C:95"
BOX_ADDRESS = "C0:E5:79:1B:E6:82"
BOX_MAC_RAW = bytes.fromhex("82 e6 1b 79 e5 c0")
SALT = bytes.fromhex("4b07dc2ae16d52ed44e2648a4f4c90b1")
ADV_PAYLOAD = bytes.fromhex("00 14 00 01 06 c0 e5 79 45 6c 95 02 01 42")


class _FakeDriver:
    def __init__(self, salt: bytes | None = SALT, started: bool = False,
                 box_mac_raw: bytes | None = BOX_MAC_RAW,
                 salt_replies: list[HuaweiSppPackage] | None = None):
        self.device_address = EARBUD_MAC
        self.started = started
        self.properties = {}
        self.salt = salt
        self.box_mac_raw = box_mac_raw
        self.salt_replies = salt_replies or []

    async def put_property(self, group, prop, value):
        self.properties[(group, prop)] = value

    async def get_property(self, group, prop=None, fallback=None):
        if group == "info" and prop is None:
            if self.box_mac_raw is None:
                return {}
            return {"field_27": self.box_mac_raw.hex()}
        return self.properties.get((group, prop), fallback)

    async def send_package(self, package, timeout=5):
        if package.command_id == INFO_COMMAND:
            if self.box_mac_raw is None:
                return None
            return HuaweiSppPackage.change_rq(
                INFO_COMMAND, [(INFO_PARAM_BOX_MAC, self.box_mac_raw)])
        if package.command_id != CMD_FIND_AUTH or self.salt is None:
            return None
        if self.salt_replies:
            return self.salt_replies.pop(0)
        return HuaweiSppPackage.change_rq(CMD_FIND_AUTH, [(1, b"1"), (5, self.salt)])


class _FakeConnection:
    def __init__(self, on_data):
        self.on_data = on_data
        self.written = []
        self.closed = False

    async def write(self, data):
        self.written.append(data)
        package = HuaweiSppPackage.from_bytes(data)
        if package.command_id == CMD_FIND_AUTH and 6 in package.parameters:
            self.on_data(HuaweiSppPackage.change_rq(
                CMD_FIND_AUTH, [(1, b"1"), (7, b"\x01")]).to_bytes())
        elif package.command_id == CMD_FIND_EARBUD_SET and package.find_param(1)[1] == 0:
            self.on_data(HuaweiSppPackage.change_rq(
                CMD_FIND_EARBUD_STATE, [(1, b"\x03"), (2, bytes([3, 0]))]).to_bytes())

    async def close(self):
        self.closed = True


class _FakeTransport:
    def __init__(self, advertisement=None, fail_open=False):
        self.advertisement = advertisement
        self.fail_open = fail_open
        self.scans = 0
        self.connection = None

    async def scan(self, timeout):
        self.scans += 1
        return [self.advertisement] if self.advertisement is not None else []

    async def open(self, address, on_data):
        if self.fail_open:
            raise RuntimeError("connect failed")
        self.connection = _FakeConnection(on_data)
        return self.connection


def _adv(earbud_mac=EARBUD_MAC, payload=None):
    if payload is None:
        mac = bytes.fromhex(earbud_mac.replace(":", ""))
        payload = bytes.fromhex("00 14 00 01 06") + mac + bytes.fromhex("02 01 42")
    return OfbBleAdvertisement(BOX_ADDRESS, "盒子", {BOX_ADV_SERVICE_UUID: payload})


@pytest.mark.asyncio
async def test_init_enables_support_when_salt_is_available():
    driver = _FakeDriver()
    handler = OfbHuaweiFindBoxHandler(_FakeTransport())
    handler.driver = driver
    await handler.on_init()

    assert driver.properties[("config", "find_box_supported")] == "true"
    assert driver.properties[("state", "find_box_ringing")] == "false"
    assert driver.properties[("state", "box_present")] == "false"
    assert driver.properties[("state", "box_mac")] == BOX_ADDRESS
    assert handler._box_address == BOX_ADDRESS
    assert handler._salt == SALT
    assert driver.properties[("config", "find_box_available")] == "true"


@pytest.mark.asyncio
async def test_salt_retries_past_a_late_box_tone_reply():
    stale = HuaweiSppPackage.change_rq(
        CMD_FIND_AUTH, [(1, b"\x10"), (2, b"\x01\x01\x03\x02\x00\x00\x00\x00\x00\x00\x64\x01")])
    driver = _FakeDriver(salt_replies=[stale])
    handler = OfbHuaweiFindBoxHandler(_FakeTransport())
    handler.driver = driver
    await handler.on_init()

    assert handler._salt == SALT
    assert driver.properties[("config", "find_box_supported")] == "true"


@pytest.mark.asyncio
async def test_init_falls_back_to_scan_without_box_mac_in_info():
    driver = _FakeDriver(box_mac_raw=None)
    handler = OfbHuaweiFindBoxHandler(_FakeTransport())
    handler.driver = driver
    await handler.on_init()

    assert ("state", "box_mac") not in driver.properties
    assert handler._box_address is None


@pytest.mark.asyncio
async def test_init_keeps_support_disabled_without_salt():
    driver = _FakeDriver(salt=None)
    handler = OfbHuaweiFindBoxHandler(_FakeTransport())
    handler.driver = driver
    await handler.on_init()

    assert driver.properties[("config", "find_box_supported")] == "false"
    assert handler._salt is None


@pytest.mark.asyncio
async def test_scan_matches_only_box_paired_with_this_earbud():
    transport = _FakeTransport(_adv())
    handler = OfbHuaweiFindBoxHandler(transport)
    handler.driver = _FakeDriver()

    box = await handler._scan_for_box(1)
    assert box is not None
    assert box.address == BOX_ADDRESS
    assert box.battery_level == 1

    transport.advertisement = _adv("11:22:33:44:55:66")
    assert await handler._scan_for_box(1) is None


@pytest.mark.asyncio
async def test_ring_and_stop_flow():
    transport = _FakeTransport()
    handler = OfbHuaweiFindBoxHandler(transport)
    driver = _FakeDriver()
    handler.driver = driver
    handler._supported = True
    handler._salt = SALT
    handler._box_address = BOX_ADDRESS
    handler._box_present = True

    assert await handler.set_property("config", "find_box", "ring") is True
    assert driver.properties[("state", "find_box_ringing")] == "true"
    assert transport.connection is not None
    assert transport.connection.written[0][4:6] == CMD_FIND_AUTH
    assert transport.connection.written[-1][4:6] == CMD_FIND_EARBUD_SET

    await asyncio.sleep(0.05)
    assert driver.properties[("state", "find_box_ringing")] == "true"

    assert await handler.set_property("config", "find_box", "stop") is True
    assert driver.properties[("state", "find_box_ringing")] == "false"
    assert transport.connection.closed


@pytest.mark.asyncio
async def test_ring_uses_forward_box_mac_without_scanning():
    transport = _FakeTransport()
    handler = OfbHuaweiFindBoxHandler(transport)
    driver = _FakeDriver()
    handler.driver = driver
    handler._supported = True
    handler._salt = SALT
    handler._box_address = BOX_ADDRESS
    handler._forward_box_mac = BOX_ADDRESS
    handler._box_present = False

    assert await handler.set_property("config", "find_box", "ring") is True
    assert transport.scans == 0
    assert driver.properties[("state", "box_present")] == "true"
    await handler._stop_ring()


@pytest.mark.asyncio
async def test_ring_rejects_when_find_box_is_unsupported():
    transport = _FakeTransport()
    handler = OfbHuaweiFindBoxHandler(transport)
    handler.driver = _FakeDriver()
    handler._supported = False

    assert await handler.set_property("config", "find_box", "ring") is False
    assert transport.connection is None


@pytest.mark.asyncio
async def test_ring_reports_failure_when_box_is_not_found():
    transport = _FakeTransport()
    handler = OfbHuaweiFindBoxHandler(transport)
    handler.driver = _FakeDriver()
    handler._supported = True
    handler._salt = SALT
    handler._box_address = None
    handler._box_present = False

    assert await handler.set_property("config", "find_box", "ring") is False
    assert transport.scans == 1
