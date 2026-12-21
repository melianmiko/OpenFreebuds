import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler.find_earbuds import OfbHonorFindEarbudsHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage as Packet
from openfreebuds.exceptions import OfbDriverError


@pytest.mark.asyncio
@pytest.mark.parametrize("connected, worn", [(0, 0), (1, 1), (1, b""), (1, 0)])
async def test_ring_right(connected, worn):
    read = Packet.read_rq(b"\x2b\x76", [1]).to_bytes()
    start = Packet(b"\x2b\x73", [(1, 2), (2, 1)]).to_bytes()
    stop = Packet(b"\x2b\x73", [(1, 2), (2, 0)]).to_bytes()
    ack = Packet(b"\x2b\x73", [(127, bytes(4))]).to_bytes()
    responses = {
        read: [Packet(b"\x2b\x76", [(1, 0), (2, 0)]).to_bytes(), Packet(b"\x2b\x77", [(1, 1)]).to_bytes()],
        Packet.read_rq(b"\x2b\x74", [1]).to_bytes(): [Packet(b"\x2b\x74", [(2, connected)]).to_bytes()],
        Packet.read_rq(b"\x2b\x25", [1, 2]).to_bytes(): [Packet(b"\x2b\x25", [(2, worn)]).to_bytes()],
        start: [ack], stop: [ack],
    }
    driver = FbDriverHuaweiGenericFixture([OfbHonorFindEarbudsHandler()], responses)
    await driver.start()
    assert await driver.get_property("find_earbuds", "left") == "true"
    responses[read] = [Packet(b"\x2b\x76", [(1, 1)]).to_bytes()]
    with pytest.raises(OfbDriverError):
        await driver.set_property("find_earbuds", "right", "true")
    allowed = connected == 1 and worn == 0
    assert (("send", start) in driver.package_log) == allowed
    if allowed:
        assert await driver.get_property("find_earbuds", "right") == "unknown"
    responses[read] = [Packet(b"\x2b\x76", [(2, 0)]).to_bytes()]
    await driver.set_property("find_earbuds", "right", "false")
    assert ("send", stop) in driver.package_log
