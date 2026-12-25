import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler.find_earbuds_v2 import OfbHuaweiFindEarbudsHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage as Packet
from openfreebuds.exceptions import OfbDriverError


def read(side: int) -> bytes:
    return Packet(b"\x2b\x5e", [(1, side)]).to_bytes()


def state(side: int, ringing: bool) -> bytes:
    return Packet(b"\x2b\x5e", [(2, bytes([side, 0 if ringing else 1]))]).to_bytes()


def ring(side: int, start: bool) -> bytes:
    return Packet(b"\x2b\x5d", [(1, bytes([side, 0 if start else 1]))]).to_bytes()


def make_driver():
    responses = {
        read(0): [state(0, False)],
        read(1): [state(1, False)],
    }
    return FbDriverHuaweiGenericFixture([OfbHuaweiFindEarbudsHandler()], responses), responses


@pytest.mark.asyncio
@pytest.mark.parametrize("side, index", [("left", 0), ("right", 1)])
async def test_ring_and_stop(side, index):
    driver, responses = make_driver()
    await driver.start()
    assert await driver.get_property("find_earbuds", side) == "false"

    responses[read(index)] = [state(index, True)]
    await driver.set_property("find_earbuds", side, "true")
    assert await driver.get_property("find_earbuds", side) == "true"
    assert ("send", ring(index, True)) in driver.package_log

    responses[read(index)] = [state(index, False)]
    await driver.set_property("find_earbuds", side, "false")
    assert await driver.get_property("find_earbuds", side) == "false"
    assert ("send", ring(index, False)) in driver.package_log


@pytest.mark.asyncio
async def test_ring_not_confirmed():
    driver, _ = make_driver()
    await driver.start()
    with pytest.raises(OfbDriverError):
        await driver.set_property("find_earbuds", "left", "true")
    assert ("send", ring(0, True)) in driver.package_log
