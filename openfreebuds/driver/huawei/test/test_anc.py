import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model.honor_earbuds_x10_pro import _HonorEarbudsX10ProAncHandler
from openfreebuds.driver.huawei.handler.anc import OfbHuaweiAncHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError


@pytest.mark.asyncio
async def test_cancellation_mode_reuses_level_reported_while_off():
    read = HuaweiSppPackage.read_rq(b"\x2b\x2a", [1, 2])
    off = HuaweiSppPackage(b"\x2b\x2a", [(1, b"\x02\x00")])
    on = HuaweiSppPackage(b"\x2b\x2a", [(1, b"\x02\x01")])
    write = HuaweiSppPackage.change_rq(b"\x2b\x04", [(1, b"\x01\x02")])
    ack = HuaweiSppPackage(b"\x2b\x04", [(2, 0)])
    responses = {read.to_bytes(): [off.to_bytes()], write.to_bytes(): [ack.to_bytes()]}
    driver = FbDriverHuaweiGenericFixture(
        [_HonorEarbudsX10ProAncHandler()],
        responses,
    )
    await driver.start()
    assert await driver.get_property("anc", "mode") == "normal"

    responses[read.to_bytes()] = [on.to_bytes()]
    await driver.set_property("anc", "mode", "cancellation")

    assert driver.package_log[0] == ("send", write.to_bytes())
    assert await driver.get_property("anc", "level") == "ultra"

    turn_off = HuaweiSppPackage.change_rq(b"\x2b\x04", [(1, b"\x00\x00")]).to_bytes()
    responses[turn_off] = [ack.to_bytes()]
    responses[read.to_bytes()] = [HuaweiSppPackage(b"\x2b\x2a", [(1, b"\x00\x00")]).to_bytes()]
    await driver.set_property("anc", "mode", "normal")

    responses[read.to_bytes()] = [on.to_bytes()]
    await driver.set_property("anc", "mode", "cancellation")
    assert driver.package_log[-4] == ("send", write.to_bytes())
    assert await driver.get_property("anc", "level") == "ultra"


@pytest.mark.asyncio
@pytest.mark.parametrize(("handler", "level"), [(OfbHuaweiAncHandler, 0xff), (_HonorEarbudsX10ProAncHandler, 0)])
async def test_anc_off_uses_the_models_existing_payload(handler, level):
    read = HuaweiSppPackage.read_rq(b"\x2b\x2a", [1, 2]).to_bytes()
    write = HuaweiSppPackage.change_rq(b"\x2b\x04", [(1, bytes([0, level]))]).to_bytes()
    ack = HuaweiSppPackage(b"\x2b\x04", [(2, 0)]).to_bytes()
    reply = HuaweiSppPackage(b"\x2b\x2a", [(1, b"\x02\x00")]).to_bytes()
    driver = FbDriverHuaweiGenericFixture([handler()], {read: [reply], write: [ack]})
    await driver.start()
    await driver.set_property("anc", "mode", "normal")
    assert driver.package_log[0] == ("send", write)


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [0, 3])
async def test_honor_anc_reports_failed_writes(status):
    read = HuaweiSppPackage.read_rq(b"\x2b\x2a", [1, 2]).to_bytes()
    write = HuaweiSppPackage.change_rq(b"\x2b\x04", [(1, b"\x01\x02")]).to_bytes()
    ack = HuaweiSppPackage(b"\x2b\x04", [(2, status)]).to_bytes()
    off = HuaweiSppPackage(b"\x2b\x2a", [(1, b"\x02\x00")]).to_bytes()
    driver = FbDriverHuaweiGenericFixture([_HonorEarbudsX10ProAncHandler()], {read: [off], write: [ack]})
    await driver.start()

    with pytest.raises(OfbDriverError, match="rejected" if status else "did not apply"):
        await driver.set_property("anc", "mode", "cancellation")
    assert await driver.get_property("anc", "mode") == "normal"
