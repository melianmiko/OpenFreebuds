import asyncio

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model import OfbDriverHuaweiPro5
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
    assert driver.handlers[0].init_success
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
    driver, responses = make_driver()
    await driver.start()
    with pytest.raises(OfbDriverError):
        await driver.set_property("find_earbuds", "left", "true")
    assert ("send", ring(0, True)) in driver.package_log

    responses[read(0)] = []
    with pytest.raises(OfbDriverError):
        await driver.set_property("find_earbuds", "left", "false")
    assert await driver.get_property("find_earbuds", "left") == "unknown"


@pytest.mark.asyncio
async def test_wait_for_new_state_of_requested_side():
    driver, _ = make_driver()
    await driver.start()
    command = asyncio.create_task(driver.set_property("find_earbuds", "left", "true"))
    for report in (state(1, False), state(0, False), state(0, True)):
        await asyncio.sleep(0.01)
        assert not command.done()
        await driver._handle_raw_pkg(report)
    await command
    assert await driver.get_property("find_earbuds", None) == {"left": "true", "right": "false"}


@pytest.mark.asyncio
async def test_restart_with_silent_left_side():
    driver, responses = make_driver()
    await driver.start()
    responses.update({read(0): [], read(1): [state(1, True)]})
    await driver.start()
    assert await driver.get_property("find_earbuds", "right") == "true"
    assert not driver.handlers[0].init_success


@pytest.mark.asyncio
async def test_pro_5_recorded_ring():
    handler = [h for h in OfbDriverHuaweiPro5("").handlers if h.handler_id == "find_earbuds"]
    driver = FbDriverHuaweiGenericFixture(handler, {
        read(0): [bytes.fromhex("5a0007002b5e020200010a4c")],
        read(1): [bytes.fromhex("5a0007002b5e02020101397d")],
    })
    await driver.start()
    assert await driver.get_property("find_earbuds", None) == {"left": "false", "right": "false"}

    driver.package_response_model[read(1)] = [bytes.fromhex("5a0007002b5e02020100295c")]
    await driver.set_property("find_earbuds", "right", "true")
    assert await driver.get_property("find_earbuds", "right") == "true"
    assert ("send", bytes.fromhex("5a0007002b5d010201005c52")) in driver.package_log

    driver.package_response_model[read(1)] = [bytes.fromhex("5a0007002b5e02020101397d")]
    await driver.set_property("find_earbuds", "right", "false")
    assert await driver.get_property("find_earbuds", "right") == "false"
    assert ("send", bytes.fromhex("5a0007002b5d010201014c73")) in driver.package_log
