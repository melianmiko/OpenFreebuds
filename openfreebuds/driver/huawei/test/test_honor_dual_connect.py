import json

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model.honor_earbuds_x10_pro import OfbDriverHonorEarbudsX10Pro
from openfreebuds.driver.huawei.handler.dual_connect.honor import OfbHonorDualConnectHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.driver.huawei.utils import crc16_xmodem
from openfreebuds.exceptions import FbMissingHandlerError, OfbDriverError


@pytest.mark.asyncio
@pytest.mark.parametrize("list_reply_missing", ["tag", "frame"])
async def test_honor_multipoint_reads_peers_and_clears_them_when_unavailable(list_reply_missing):
    def peer(name, identifier, connected):
        entry = b"\x03" + bytes([len(name)]) + name
        entry += b"\x05" + bytes([len(identifier)]) + identifier
        entry += b"\x06\x01" + bytes([connected])
        return b"\x02" + bytes([len(entry)]) + entry

    read_switch = HuaweiSppPackage.read_rq(b"\x2b\x2e", [1]).to_bytes()
    read_devices = HuaweiSppPackage.read_rq(b"\x2b\x33", [1]).to_bytes()
    write_switch = HuaweiSppPackage.change_rq(b"\x2b\x2f", [(1, 0)]).to_bytes()
    responses = {
        read_switch: [HuaweiSppPackage(b"\x2b\x2e", [(1, 1)]).to_bytes()],
        read_devices: [HuaweiSppPackage(b"\x2b\x33", [
            (1, peer(b"Laptop", b"A" * 44, 1) + peer(b"Phone", b"B" * 44, 0)),
        ]).to_bytes()],
        write_switch: [HuaweiSppPackage(b"\x2b\x2f", [(127, bytes.fromhex("000186a0"))]).to_bytes()],
    }
    driver = FbDriverHuaweiGenericFixture([OfbHonorDualConnectHandler()], responses)
    await driver.start()

    assert await driver.get_property("dual_connect", "enabled") == "true"
    assert await driver.get_property("dual_connect", "manage_devices") == "false"
    devices = json.loads(await driver.get_property("dual_connect", "devices"))
    assert [(device["name"], device["connected"]) for device in devices.values()] == [
        ("Laptop", True), ("Phone", False),
    ]
    assert not any(device["playing"] for device in devices.values())

    for prop in ("preferred_device", "test:connected", "test:auto_connect", "test:name"):
        with pytest.raises(FbMissingHandlerError):
            await driver.set_property("dual_connect", prop, "false")
    assert not driver.package_log

    responses[read_switch] = [HuaweiSppPackage(b"\x2b\x2e", [(1, 0)]).to_bytes()]
    responses[read_devices] = [HuaweiSppPackage(b"\x2b\x33").to_bytes()] if list_reply_missing == "tag" else []
    await driver.set_property("dual_connect", "enabled", "false")
    assert await driver.get_property("dual_connect", "enabled") == "false"
    assert json.loads(await driver.get_property("dual_connect", "devices")) == {}

    if list_reply_missing == "frame":
        with pytest.raises(OfbDriverError, match="did not report their paired devices"):
            await driver.set_property("dual_connect", "refresh", "1")


@pytest.mark.asyncio
@pytest.mark.parametrize("actual", [0, 1])
async def test_honor_multipoint_reads_back_after_missing_write_ack(actual):
    read_switch = HuaweiSppPackage.read_rq(b"\x2b\x2e", [1]).to_bytes()
    read_devices = HuaweiSppPackage.read_rq(b"\x2b\x33", [1]).to_bytes()
    responses = {
        read_switch: [HuaweiSppPackage(b"\x2b\x2e", [(1, 1)]).to_bytes()],
        read_devices: [HuaweiSppPackage(b"\x2b\x33").to_bytes()],
    }
    driver = FbDriverHuaweiGenericFixture([OfbHonorDualConnectHandler()], responses)
    await driver.start()

    responses[read_switch] = [HuaweiSppPackage(b"\x2b\x2e", [(1, actual)]).to_bytes()]
    if actual:
        with pytest.raises(OfbDriverError, match="did not apply"):
            await driver.set_property("dual_connect", "enabled", "false")
    else:
        await driver.set_property("dual_connect", "enabled", "false")

    assert await driver.get_property("dual_connect", "enabled") == json.dumps(bool(actual))


@pytest.mark.asyncio
@pytest.mark.parametrize("second_connected", [None, False, True])
async def test_honor_multipoint_refresh_reads_wire_lengths(second_connected):
    # X10 Pro 2B 33 reply layout, with replacement names and opaque IDs.
    first = b"\x02\x4a\x03\x0cmain-host-01\x04\x03\x00\x00\x00\x05\x2c" + b"A" * 44
    first += b"\x06\x01\x01\x07\x01\x01\x08\x01\x01"
    expected = [("main-host-01", True, True)]
    if second_connected is None:
        frame = bytes.fromhex("5a0051002b33014c") + first
    else:
        second = b"\x02\x46\x03\x0asecond-mba\x04\x03\x00\x00\x00\x05\x2a" + b"B" * 42
        second += b"\x06\x01" + bytes([second_connected]) + b"\x07\x01\x00\x08\x01\x00"
        frame = bytes.fromhex("5a009a002b33018114") + first + second
        expected.append(("second-mba", second_connected, False))
    frame += crc16_xmodem(frame)

    read_switch = HuaweiSppPackage.read_rq(b"\x2b\x2e", [1]).to_bytes()
    read_devices = HuaweiSppPackage.read_rq(b"\x2b\x33", [1]).to_bytes()
    responses = {read_switch: [HuaweiSppPackage(b"\x2b\x2e", [(1, 1)]).to_bytes()]}
    driver = FbDriverHuaweiGenericFixture([OfbHonorDualConnectHandler()], responses)
    driver.variable_tlv_commands = OfbDriverHonorEarbudsX10Pro.variable_tlv_commands
    # Start with no tag 1, then exercise the panel's explicit refresh path.
    responses[read_devices] = [HuaweiSppPackage(b"\x2b\x33").to_bytes()]
    await driver.start()
    assert json.loads(await driver.get_property("dual_connect", "devices")) == {}
    responses[read_devices] = [frame]
    await driver.set_property("dual_connect", "refresh", "1")

    devices = json.loads(await driver.get_property("dual_connect", "devices"))
    assert [(device["name"], device["connected"], device["playing"]) for device in devices.values()] == expected
