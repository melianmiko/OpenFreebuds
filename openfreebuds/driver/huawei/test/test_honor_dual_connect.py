import json
from unittest.mock import AsyncMock

import pytest

import openfreebuds_backend
from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model.honor_earbuds_x10_pro import OfbDriverHonorEarbudsX10Pro
from openfreebuds.driver.huawei.handler.dual_connect.honor import OfbHonorDualConnectHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.driver.huawei.utils import crc16_xmodem
from openfreebuds.exceptions import FbMissingHandlerError, OfbDriverError


def _peer(name: bytes, identifier: bytes, connected: bool):
    entry = b"\x03" + bytes([len(name)]) + name
    entry += b"\x05" + bytes([len(identifier)]) + identifier
    entry += b"\x06\x01" + bytes([connected])
    return b"\x02" + bytes([len(entry)]) + entry


@pytest.mark.asyncio
@pytest.mark.parametrize("list_reply_missing", ["tag", "frame"])
async def test_honor_multipoint_reads_peers_and_clears_them_when_unavailable(list_reply_missing):
    read_switch = HuaweiSppPackage.read_rq(b"\x2b\x2e", [1]).to_bytes()
    read_devices = HuaweiSppPackage.read_rq(b"\x2b\x33", [1]).to_bytes()
    read_current = HuaweiSppPackage.read_rq(b"\x2b\x39", [1]).to_bytes()
    write_switch = HuaweiSppPackage.change_rq(b"\x2b\x2f", [(1, 0)]).to_bytes()
    responses = {
        read_switch: [HuaweiSppPackage(b"\x2b\x2e", [(1, 1)]).to_bytes()],
        read_devices: [HuaweiSppPackage(b"\x2b\x33", [
            (1, _peer(b"Laptop", b"A" * 44, True) + _peer(b"Phone", b"B" * 44, False)),
        ]).to_bytes()],
        read_current: [HuaweiSppPackage(b"\x2b\x39", [(1, b"A" * 44)]).to_bytes()],
        write_switch: [HuaweiSppPackage(b"\x2b\x2f", [(127, bytes.fromhex("000186a0"))]).to_bytes()],
    }
    driver = FbDriverHuaweiGenericFixture([OfbHonorDualConnectHandler()], responses)
    await driver.start()

    assert await driver.get_property("dual_connect", "enabled") == "true"
    assert await driver.get_property("dual_connect", "manage_devices") == "false"
    assert await driver.get_property("dual_connect", "disconnect_devices") == "true"
    assert await driver.get_property("dual_connect", "unpair_devices") == "true"
    assert await driver.get_property("dual_connect", "current_host") == (b"A" * 44).hex()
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
    assert await driver.get_property("dual_connect", "current_host") == ""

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
    read_current = HuaweiSppPackage.read_rq(b"\x2b\x39", [1]).to_bytes()
    responses = {
        read_switch: [HuaweiSppPackage(b"\x2b\x2e", [(1, 1)]).to_bytes()],
        read_current: [HuaweiSppPackage(b"\x2b\x39", [(1, b"A" * 44)]).to_bytes()],
    }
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
    assert await driver.get_property("dual_connect", "current_host") == (b"A" * 44).hex()


@pytest.mark.asyncio
@pytest.mark.parametrize("disconnect_current", [False, True])
async def test_honor_multipoint_confirms_disconnect_without_an_ack(disconnect_current, monkeypatch):
    identifier = b"A" * 44
    read_switch = HuaweiSppPackage.read_rq(b"\x2b\x2e", [1]).to_bytes()
    read_devices = HuaweiSppPackage.read_rq(b"\x2b\x33", [1]).to_bytes()
    read_current = HuaweiSppPackage.read_rq(b"\x2b\x39", [1]).to_bytes()
    disconnect = HuaweiSppPackage.change_rq_nowait(b"\x2b\x34", [(1, identifier), (2, 0)]).to_bytes()

    def list_reply(connected):
        return [HuaweiSppPackage(b"\x2b\x33", [(1, _peer(b"Laptop", identifier, connected))]).to_bytes()]

    responses = {
        read_switch: [HuaweiSppPackage(b"\x2b\x2e", [(1, 1)]).to_bytes()],
        read_devices: list_reply(1),
        read_current: [HuaweiSppPackage(b"\x2b\x39", [(1, identifier if disconnect_current else b"B" * 44)]).to_bytes()],
    }
    driver = FbDriverHuaweiGenericFixture([OfbHonorDualConnectHandler()], responses)
    await driver.start()

    async def is_online():
        return not disconnect_current

    send_nowait = driver._send_nowait

    async def send(package):
        await send_nowait(package)
        if package.to_bytes() == disconnect:
            responses[read_devices] = [] if disconnect_current else list_reply(0)

    monkeypatch.setattr(driver, "_send_nowait", send)
    monkeypatch.setattr(driver, "is_device_online", is_online)
    await driver.set_property("dual_connect", "disconnect", identifier.hex())

    sent = [packet for direction, packet in driver.package_log if direction == "send"]
    assert sent == [read_devices, read_current, disconnect] + ([] if disconnect_current else [read_devices])
    if not disconnect_current:
        await driver.set_property("dual_connect", "disconnect", identifier.hex())
        with pytest.raises(OfbDriverError, match="no longer list"):
            await driver.set_property("dual_connect", "disconnect", "unknown")
        assert driver.package_log.count(("send", disconnect)) == 1
        devices = json.loads(await driver.get_property("dual_connect", "devices"))
        assert devices[identifier.hex()]["connected"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("peer_connected", [False, True])
async def test_honor_multipoint_unpairs_only_the_selected_peer(peer_connected, monkeypatch):
    laptop = b"A" * 44
    phone = b"B" * 44
    read_switch = HuaweiSppPackage.read_rq(b"\x2b\x2e", [1]).to_bytes()
    read_devices = HuaweiSppPackage.read_rq(b"\x2b\x33", [1]).to_bytes()
    read_current = HuaweiSppPackage.read_rq(b"\x2b\x39", [1]).to_bytes()
    unpair = HuaweiSppPackage.change_rq_nowait(b"\x2b\x34", [(1, phone), (2, 2)]).to_bytes()

    def list_reply(*rows):
        return [HuaweiSppPackage(b"\x2b\x33", [(1, b"".join(rows))]).to_bytes()]

    laptop_row = _peer(b"Laptop", laptop, True)
    responses = {
        read_switch: [HuaweiSppPackage(b"\x2b\x2e", [(1, 1)]).to_bytes()],
        read_devices: list_reply(laptop_row, _peer(b"Phone", phone, peer_connected)),
        read_current: [HuaweiSppPackage(b"\x2b\x39", [(1, laptop)]).to_bytes()],
    }
    driver = FbDriverHuaweiGenericFixture([OfbHonorDualConnectHandler()], responses)
    await driver.start()

    with pytest.raises(OfbDriverError, match="now the current host"):
        await driver.set_property("dual_connect", "unpair", laptop.hex())
    responses[read_current] = [HuaweiSppPackage(b"\x2b\x39").to_bytes()]
    with pytest.raises(OfbDriverError, match="did not identify the current host"):
        await driver.set_property("dual_connect", "unpair", phone.hex())
    assert [packet for direction, packet in driver.package_log if direction == "send"] == [read_devices, read_current] * 2

    responses[read_current] = [HuaweiSppPackage(b"\x2b\x39", [(1, laptop)]).to_bytes()]
    send_nowait = driver._send_nowait

    async def send(package):
        await send_nowait(package)
        if package.to_bytes() == unpair:
            responses[read_devices] = list_reply()
        elif package.to_bytes() == read_devices and responses[read_devices] == list_reply():
            responses[read_devices] = list_reply(laptop_row)

    monkeypatch.setattr(driver, "_send_nowait", send)
    driver.package_log.clear()
    await driver.set_property("dual_connect", "unpair", phone.hex())

    sent = [packet for direction, packet in driver.package_log if direction == "send"]
    assert sent == [read_devices, read_current, unpair, read_devices, read_devices]
    devices = json.loads(await driver.get_property("dual_connect", "devices"))
    assert list(devices) == [laptop.hex()]
    assert devices[laptop.hex()]["connected"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize(("reply_status", "control_online", "remove_ok", "error"), [
    (b"\x00\x01\x86\xa0", True, True, None),
    (None, False, True, None),
    (None, False, False, None),
    (None, True, True, "did not confirm"),
    (b"\x00\x01\x86\xa1", False, True, "rejected"),
])
async def test_honor_unpairs_the_current_host(reply_status, control_online, remove_ok, error, monkeypatch):
    current = b"A" * 44
    read_switch = HuaweiSppPackage.read_rq(b"\x2b\x2e", [1]).to_bytes()
    read_devices = HuaweiSppPackage.read_rq(b"\x2b\x33", [1]).to_bytes()
    read_current = HuaweiSppPackage.read_rq(b"\x2b\x39", [1]).to_bytes()
    unpair = HuaweiSppPackage.change_rq(b"\x2b\x34", [(1, current), (2, 2)]).to_bytes()
    responses = {
        read_switch: [HuaweiSppPackage(b"\x2b\x2e", [(1, 1)]).to_bytes()],
        read_devices: [HuaweiSppPackage(b"\x2b\x33", [(1, _peer(b"Laptop", current, True))]).to_bytes()],
        read_current: [HuaweiSppPackage(b"\x2b\x39", [(1, current)]).to_bytes()],
    }
    if reply_status is not None:
        responses[unpair] = [HuaweiSppPackage(b"\x2b\x34", [(127, reply_status)]).to_bytes()]
    remove = AsyncMock(return_value=remove_ok)
    monkeypatch.setattr(openfreebuds_backend, "bt_unpair", remove, raising=False)
    driver = FbDriverHuaweiGenericFixture([OfbHonorDualConnectHandler()], responses)
    driver.device_address = "earbuds"
    monkeypatch.setattr(driver, "get_local_bluetooth_address", lambda: "local adapter")
    monkeypatch.setattr(driver, "healthy", lambda: control_online)
    await driver.start()
    assert await driver.get_property("dual_connect", "unpair_current_host") == "true"

    with pytest.raises(OfbDriverError, match="selected device as the current host"):
        await driver.set_property("dual_connect", "unpair_current", (b"B" * 44).hex())
    remove.assert_not_awaited()
    assert driver.package_log.count(("send", unpair)) == 0

    if error:
        with pytest.raises(OfbDriverError, match=error):
            await driver.set_property("dual_connect", "unpair_current", current.hex())
        remove.assert_not_awaited()
    else:
        result = await driver.set_property("dual_connect", "unpair_current", current.hex())
        assert result == {"earbuds_confirmed": reply_status is not None, "local_pairing_removed": remove_ok}
        remove.assert_awaited_once_with("earbuds", "local adapter")
    assert driver.package_log.count(("send", unpair)) == 1
