import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model.honor_earbuds_x10_pro import _HonorEarbudsX10ProWearHandler
from openfreebuds.driver.huawei.handler.state_in_ear import OfbHuaweiStateInEarHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError


@pytest.mark.asyncio
async def test_x10_pro_reads_initial_wear_state():
    request = HuaweiSppPackage.read_rq(b'\x2b\x25', [1, 2])
    response = HuaweiSppPackage(b'\x2b\x25', [(1, 1), (2, 1)])
    handler = _HonorEarbudsX10ProWearHandler()
    responses = {request.to_bytes(): [response.to_bytes()]}
    driver = FbDriverHuaweiGenericFixture([handler], responses)
    await driver.start()

    assert await driver.get_property("state", "in_ear") == "true"

    responses[request.to_bytes()] = [HuaweiSppPackage(b'\x2b\x25', [(1, 1)]).to_bytes()]
    with pytest.raises(OfbDriverError, match="both wear states"):
        await handler.on_init()
    assert await driver.get_property("state", "in_ear") == "false"


@pytest.mark.asyncio
async def test_per_ear_notifications():
    driver = FbDriverHuaweiGenericFixture([OfbHuaweiStateInEarHandler()], {})
    await driver.start()

    for first, second, expected in [(1, 1, "true"), (0, 1, "false"), (1, 0, "false"), (0, 0, "false"), (1, 1, "true")]:
        package = HuaweiSppPackage(b'+\x25', [(1, first), (2, second)])
        await driver._handle_raw_pkg(package.to_bytes())
        assert await driver.get_property("state", "in_ear") == expected


@pytest.mark.asyncio
async def test_single_earbud_with_in_case_state():
    request = HuaweiSppPackage.read_rq(b'\x2b\x25', [1, 2, 3, 4])
    response = HuaweiSppPackage(b'\x2b\x25', [(1, 1), (2, 0), (3, 0), (4, 1)])
    handler = OfbHuaweiStateInEarHandler(w_read=True, w_in_case=True)
    driver = FbDriverHuaweiGenericFixture([handler], {request.to_bytes(): [response.to_bytes()]})
    await driver.start()

    assert await driver.get_property("state", "in_ear") == "true"

    cases = [
        (0, 0, 0, 1, "false"),  # left taken out, right in case
        (0, 1, 1, 0, "true"),   # right worn, left in case
        (0, 0, 1, 0, "false"),  # right taken out, left in case
        (1, 1, 0, 0, "true"),   # both worn
        (0, 1, 0, 0, "false"),  # both used, left taken out
        (1, 0, 0, 0, "false"),  # both used, right taken out
        (0, 0, 1, 1, "false"),  # both in case
    ]
    for p1, p2, p3, p4, expected in cases:
        package = HuaweiSppPackage(b'\x2b\x25', [(1, p1), (2, p2), (3, p3), (4, p4)])
        await driver._handle_raw_pkg(package.to_bytes())
        assert await driver.get_property("state", "in_ear") == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("param", [8, 9])
async def test_legacy_notifications(param):
    driver = FbDriverHuaweiGenericFixture([OfbHuaweiStateInEarHandler()], {})
    await driver.start()

    for value, expected in [(1, "true"), (0, "false")]:
        package = HuaweiSppPackage(b'+\x03', [(param, value)])
        await driver._handle_raw_pkg(package.to_bytes())
        assert await driver.get_property("state", "in_ear") == expected
