from binascii import crc_hqx

import pytest

from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.driver.per_model.honor_earbuds_x10_pro import OfbDriverHonorEarbudsX10Pro
from openfreebuds.driver.huawei.package import HuaweiSppPackage


@pytest.mark.parametrize("length", [128, 255])
def test_huawei_tlv_uses_one_byte_length_by_default(length):
    value = bytes(range(length))
    wire = HuaweiSppPackage(b"\x01\x20", [(1, value)]).to_bytes()
    assert wire[6:8] == bytes([1, length])
    assert HuaweiSppPackage.from_bytes(wire, validate_checksum=True).parameters == {1: value}


@pytest.mark.asyncio
@pytest.mark.parametrize(("opt_in", "command", "expected_prefix"), [
    (False, b"\x2b\x33", b"\x00"),
    (True, b"\x2b\x32", b"\x00"),
    (True, b"\x2b\x33", b""),
])
async def test_variable_tlv_length_only_applies_to_opted_in_commands(opt_in, command, expected_prefix):
    value = b"A" * 128
    # 0x81 0x00 means 128 with a variable length, or 129 with a one-byte length.
    frame = bytes.fromhex("5a008600") + command + b"\x01\x81\x00" + value
    frame += crc_hqx(frame, 0).to_bytes(2, "big")

    request = HuaweiSppPackage.read_rq(command, [1])
    driver = FbDriverHuaweiGenericFixture([], {request.to_bytes(): [frame]})
    if opt_in:
        driver.variable_tlv_commands = OfbDriverHonorEarbudsX10Pro.variable_tlv_commands
    reply = await driver.send_package(request)
    assert reply.parameters == {1: expected_prefix + value}
