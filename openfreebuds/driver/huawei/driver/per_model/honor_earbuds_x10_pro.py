import asyncio
from contextlib import suppress

from openfreebuds.driver.huawei.driver.generic import OfbDriverHuaweiGeneric
from openfreebuds.driver.huawei.handler import (
    OfbHuaweiAncHandler,
    OfbHuaweiBatteryHandler,
    OfbHuaweiInfoHandler,
    OfbHuaweiStateInEarHandler,
)
from openfreebuds.driver.huawei.handler.dual_connect.honor import OfbHonorDualConnectHandler
from openfreebuds.driver.huawei.handler.find_earbuds import OfbHonorFindEarbudsHandler
from openfreebuds.driver.huawei.handler.honor_anc_cycle import OfbHonorAncCycleHandler
from openfreebuds.driver.huawei.handler.honor_properties import OfbHonorPropertiesHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError


class _HonorEarbudsX10ProAncHandler(OfbHuaweiAncHandler):
    def __init__(self):
        super().__init__(w_cancel_lvl=True, w_cancel_dynamic=True)
        self._cancel_level: int | None = None
        self._lock = asyncio.Lock()

    async def on_package(self, pkg: HuaweiSppPackage):
        state = pkg.find_param(1)
        if len(state) == 2:
            level, mode = state
            # An Off reply can seed the level, but cannot replace a known cancellation level.
            if level in self.cancel_level_options and (mode == 1 or (mode == 0 and self._cancel_level is None)):
                self._cancel_level = level
        await super().on_package(pkg)

    async def set_property(self, group: str, prop: str, value: str):
        async with self._lock:
            if prop == "level" and self.active_mode != 1:
                raise OfbDriverError("Select noise cancellation before changing its level")
            await super().set_property(group, prop, value)

    def _mode_change_data(self, mode: int) -> bytes:
        if mode == 0:
            return b"\x00\x00"
        if mode == 1:
            # Use Dynamic if the earbuds haven't reported a cancellation level yet.
            level = self._cancel_level if self._cancel_level is not None else 3
            return bytes([mode, level])
        return super()._mode_change_data(mode)

    async def _write_anc(self, data: bytes):
        reply = await self._send_anc(data)
        if reply.find_param(2) != b"\x00":
            with suppress(TimeoutError, ConnectionError, OfbDriverError):
                await self.on_init()
            raise OfbDriverError("The earbuds rejected the noise control setting")

        response = await self._read_anc()
        await self.on_package(response)
        state = response.find_param(1)
        mode, level = data
        if len(state) != 2 or state[1] != mode or (mode == 1 and state[0] != level):
            raise OfbDriverError("The earbuds did not apply the noise control setting")


class _HonorEarbudsX10ProWearHandler(OfbHuaweiStateInEarHandler):
    async def on_init(self):
        try:
            response = await self.driver.send_package(HuaweiSppPackage.read_rq(b"\x2b\x25", [1, 2]), timeout=2)
            if any(response.find_param(tag) not in (b"\x00", b"\x01") for tag in (1, 2)):
                raise OfbDriverError("The earbuds did not report both wear states")
        except (TimeoutError, ConnectionError, OfbDriverError):
            await super().on_init()
            raise
        await self.on_package(response)


class OfbDriverHonorEarbudsX10Pro(OfbDriverHuaweiGeneric):
    """HONOR Earbuds X10 Pro (SCT-T10C), using standard SPP."""

    variable_tlv_commands = (b"\x2b\x33",)

    def __init__(self, address):
        super().__init__(address)
        self._spp_service_port = 1
        self.handlers = [
            OfbHuaweiInfoHandler(),
            OfbHuaweiBatteryHandler(),
            _HonorEarbudsX10ProWearHandler(),
            _HonorEarbudsX10ProAncHandler(),
            OfbHonorDualConnectHandler(),
            OfbHonorPropertiesHandler(),
            OfbHonorAncCycleHandler(),
            OfbHonorFindEarbudsHandler(),
        ]
