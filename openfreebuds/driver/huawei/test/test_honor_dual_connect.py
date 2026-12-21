import json

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model.honor_earbuds_x10_pro import OfbDriverHonorEarbudsX10Pro
from openfreebuds.driver.huawei.handler.dual_connect.honor import OfbHonorDualConnectHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage, read_variable_tlvs
from openfreebuds.driver.huawei.utils import crc16_xmodem
from openfreebuds.exceptions import OfbDriverError

HOST, PEER = b"A" * 44, b"B" * 42


def _list(connected=True, removed=False):
    # X10 Pro 2B 33 layout with replacement names and opaque IDs.
    first = b"\x02\x4a\x03\x0cmain-host-01\x04\x03\x00\x00\x00\x05\x2c" + HOST
    first += b"\x06\x01\x01\x07\x01\x01\x08\x01\x01"
    if removed:
        return HuaweiSppPackage(b"\x2b\x33", [(1, first)]).to_bytes()
    second = b"\x02\x46\x03\x0asecond-mba\x04\x03\x00\x00\x00\x05\x2a" + PEER
    second += b"\x06\x01" + bytes([connected]) + b"\x07\x01\x00\x08\x01\x00"
    frame = bytes.fromhex("5a009a002b33018114") + first + second
    return frame + crc16_xmodem(frame)


@pytest.mark.asyncio
@pytest.mark.parametrize("unpair", [False, True])
async def test_manage_peer(unpair, monkeypatch):
    switch, devices, host = [HuaweiSppPackage.read_rq(cmd, [1]).to_bytes()
                             for cmd in (b"\x2b\x2e", b"\x2b\x33", b"\x2b\x39")]
    responses = {
        switch: [HuaweiSppPackage(b"\x2b\x2e", [(1, 1)]).to_bytes()],
        devices: [_list()],
        host: [HuaweiSppPackage(b"\x2b\x39", [(1, HOST)]).to_bytes()],
    }
    driver = FbDriverHuaweiGenericFixture([OfbHonorDualConnectHandler()], responses)
    driver.variable_tlv_commands = OfbDriverHonorEarbudsX10Pro.variable_tlv_commands
    await driver.start()
    rows = json.loads(await driver.get_property("dual_connect", "devices"))
    assert rows[HOST.hex()]["playing"] and not rows[HOST.hex()]["can_unpair"]
    assert rows[PEER.hex()]["can_toggle"] and rows[PEER.hex()]["name"] == "second-mba"

    field, value = ("name", "") if unpair else ("connected", "false")
    for current in (PEER, b"", b"unknown"):
        responses[host] = [HuaweiSppPackage(b"\x2b\x39", [(1, current)]).to_bytes()]
        with pytest.raises(OfbDriverError):
            await driver.set_property("dual_connect", f"{PEER.hex()}:{field}", value)
    assert all(packet in (devices, host) for direction, packet in driver.package_log if direction == "send")

    responses[host] = [HuaweiSppPackage(b"\x2b\x39", [(1, HOST)]).to_bytes()]
    change = HuaweiSppPackage(b"\x2b\x34", [(1, PEER), (2, 2 if unpair else 0)]).to_bytes()
    send = driver._send_nowait

    async def respond(request):
        await send(request)
        if request.to_bytes() == change:
            responses[devices] = [_list(connected=False, removed=unpair)]

    monkeypatch.setattr(driver, "_send_nowait", respond)
    await driver.set_property("dual_connect", f"{PEER.hex()}:{field}", value)
    rows = json.loads(await driver.get_property("dual_connect", "devices"))
    assert driver.package_log.count(("send", change)) == 1
    assert rows[HOST.hex()]["connected"]
    if unpair:
        assert PEER.hex() not in rows
    else:
        assert not rows[PEER.hex()]["connected"] and rows[PEER.hex()]["can_unpair"]

    write = HuaweiSppPackage(b"\x2b\x2f", [(1, 0)]).to_bytes()
    responses[write] = [HuaweiSppPackage(b"\x2b\x2f").to_bytes()]
    responses[switch] = [HuaweiSppPackage(b"\x2b\x2e", [(1, 0)]).to_bytes()]
    await driver.set_property("dual_connect", "enabled", "false")
    assert ("send", write) in driver.package_log
    assert await driver.get_property("dual_connect", "enabled") == "false"


def test_variable_lengths_are_opt_in():
    frame = HuaweiSppPackage(b"\x2b\x33", [(1, bytes(130))]).to_bytes()
    assert HuaweiSppPackage.from_bytes(frame).find_param(1) == bytes(130)
    for truncated in (b"\x01\x81", b"\x01\x02\x00"):
        with pytest.raises(ValueError):
            list(read_variable_tlvs(truncated))
