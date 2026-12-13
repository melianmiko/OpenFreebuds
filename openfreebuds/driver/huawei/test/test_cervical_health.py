"""Dormant cervical-health probe tests.

The handler is not mounted on any driver: Eyewear 2 echoes the 0x2B77 switch
query but never sends posture frames. These tests keep the probe logic correct
in case the data path is found later.

Command IDs come from the official Command class (GLASS_SWITCH_QUERY 0x77,
GLASS_SWITCH_SETTING 0x76, GLASS_DATA_HEAD 0x73); the 0x2B service byte follows
the other intelligent-service commands.
"""

import pytest

from openfreebuds.driver.huawei.constants import (
    CMD_CERVICAL_DATA_HEAD,
    CMD_CERVICAL_SWITCH_QUERY,
    CMD_CERVICAL_SWITCH_WRITE,
)
from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler import OfbHuaweiCervicalHealthHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage

STATE_RQ = HuaweiSppPackage.change_rq(CMD_CERVICAL_SWITCH_QUERY, [(1, b"")]).to_bytes()
SET_OFF_RQ = HuaweiSppPackage.change_rq(CMD_CERVICAL_SWITCH_WRITE, [(1, 0)]).to_bytes()

STATE_ON = HuaweiSppPackage.change_rq(CMD_CERVICAL_SWITCH_QUERY, [(1, b"\x01")]).to_bytes()
STATE_OFF = HuaweiSppPackage.change_rq(CMD_CERVICAL_SWITCH_QUERY, [(1, b"\x00")]).to_bytes()
SET_ACK = HuaweiSppPackage.change_rq(CMD_CERVICAL_SWITCH_WRITE, [(1, b"")]).to_bytes()
DATA_FRAME = HuaweiSppPackage.change_rq(CMD_CERVICAL_DATA_HEAD, [(1, b"\x01\x02\x03\x04")]).to_bytes()


class SequencingFixture(FbDriverHuaweiGenericFixture):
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
        handlers=[OfbHuaweiCervicalHealthHandler()],
        response_sequences=response_sequences,
    )
    await driver.start()
    return driver


@pytest.mark.asyncio
async def test_state_is_published():
    driver = await create_driver({STATE_RQ: [[STATE_ON]]})

    assert await driver.get_property("health", "cervical_supported") == "true"
    assert await driver.get_property("health", "cervical_enabled") == "true"


@pytest.mark.asyncio
async def test_write_state_off():
    driver = await create_driver({
        STATE_RQ: [[STATE_ON], [STATE_OFF]],
        SET_OFF_RQ: [[SET_ACK]],
    })

    assert await driver.set_property("health", "cervical_enabled", "false") is True
    assert await driver.get_property("health", "cervical_enabled") == "false"


@pytest.mark.asyncio
async def test_data_frame_is_counted():
    driver = await create_driver({STATE_RQ: [[STATE_ON]]})

    await driver._handle_raw_pkg(DATA_FRAME)
    assert await driver.get_property("health", "cervical_frame_count") == "1"
    assert (await driver.get_property("health", "cervical_last_frame")) == DATA_FRAME.hex()


@pytest.mark.asyncio
async def test_unsupported_device_is_hidden_and_read_only():
    driver = await create_driver({})

    assert await driver.get_property("health", "cervical_supported") == "false"
    assert await driver.set_property("health", "cervical_enabled", "true") is False
