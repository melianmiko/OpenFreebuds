"""Quiet-environment volume reduction tests (official smart_call_volume).

Protocol from the official SmartCallVolumeApi -> q9/b -> mbb/d chain:
  state query  2b 23 01 00 -> 2b 23 01 01 <0/1>
  state write  2b 22 01 01 <0/1>
"""

import pytest

from openfreebuds.driver.huawei.constants import (
    CMD_SMART_CALL_VOLUME_QUERY,
    CMD_SMART_CALL_VOLUME_WRITE,
)
from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler import OfbHuaweiSmartCallVolumeHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage

STATE_RQ = HuaweiSppPackage.change_rq(
    CMD_SMART_CALL_VOLUME_QUERY, [(1, b"")]).to_bytes()
STATE_ON = HuaweiSppPackage.change_rq(
    CMD_SMART_CALL_VOLUME_QUERY, [(1, b"\x01")]).to_bytes()
STATE_OFF = HuaweiSppPackage.change_rq(
    CMD_SMART_CALL_VOLUME_QUERY, [(1, b"\x00")]).to_bytes()
NO_STATE = HuaweiSppPackage.change_rq(
    CMD_SMART_CALL_VOLUME_QUERY, [(1, b"")]).to_bytes()

SET_OFF_RQ = HuaweiSppPackage.change_rq(
    CMD_SMART_CALL_VOLUME_WRITE, [(1, 0)]).to_bytes()
ACK = HuaweiSppPackage.change_rq(
    CMD_SMART_CALL_VOLUME_WRITE, [(1, b"")]).to_bytes()


class SequencingFixture(FbDriverHuaweiGenericFixture):
    """Fake driver that consumes one response list per identical request."""

    def __init__(self, handlers, response_sequences):
        super().__init__(handlers=handlers, package_response_model={})
        self.response_sequences = response_sequences

    async def _send_nowait(self, pkg: HuaweiSppPackage):
        rx = pkg.to_bytes()
        self.package_log.append(("send", rx))
        queue = self.response_sequences.get(rx)
        if queue:
            for tx in queue.pop(0):
                await self._handle_raw_pkg(tx)


async def create_driver(response_sequences):
    driver = SequencingFixture(
        handlers=[OfbHuaweiSmartCallVolumeHandler()],
        response_sequences=response_sequences,
    )
    await driver.start()
    return driver


@pytest.mark.asyncio
async def test_read_state_on():
    driver = await create_driver({STATE_RQ: [[STATE_ON]]})
    props = await driver.get_property("sound", None)

    assert props["smart_call_volume_supported"] == "true"
    assert props["smart_call_volume"] == "true"


@pytest.mark.asyncio
async def test_write_state_off():
    driver = await create_driver({
        STATE_RQ: [[STATE_ON], [STATE_OFF]],
        SET_OFF_RQ: [[ACK]],
    })

    assert await driver.get_property("sound", "smart_call_volume") == "true"
    assert await driver.set_property("sound", "smart_call_volume", "false") is True
    assert await driver.get_property("sound", "smart_call_volume") == "false"


@pytest.mark.asyncio
async def test_unsupported_when_no_state_field():
    driver = await create_driver({STATE_RQ: [[NO_STATE]]})

    assert await driver.get_property("sound", "smart_call_volume_supported") == "false"
    assert await driver.set_property("sound", "smart_call_volume", "true") is False
