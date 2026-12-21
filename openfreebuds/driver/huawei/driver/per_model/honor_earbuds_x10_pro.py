import asyncio
from contextlib import suppress

from openfreebuds.driver.huawei.constants import CMD_LONG_TAP_SPLIT_READ_ANC, CMD_LONG_TAP_SPLIT_WRITE_ANC
from openfreebuds.driver.huawei.driver.generic import OfbDriverHuaweiGeneric
from openfreebuds.driver.huawei.handler import (
    OfbHuaweiActionLongTapSplitHandler,
    OfbHuaweiAncHandler,
    OfbHuaweiBatteryHandler,
    OfbHuaweiInfoHandler,
    OfbHuaweiStateInEarHandler,
)
from openfreebuds.driver.huawei.handler.dual_connect.honor import OfbHonorDualConnectHandler
from openfreebuds.driver.huawei.handler.find_earbuds import OfbHonorFindEarbudsHandler
from openfreebuds.driver.huawei.handler.honor_properties import OfbHonorPropertiesHandler, publish_awareness_level
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError
from openfreebuds.utils import reverse_dict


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
        if self.active_mode == 2:
            await publish_awareness_level(self.driver)

    async def set_property(self, group: str, prop: str, value: str):
        async with self._lock:
            if prop == "mode":
                mode = reverse_dict(self.mode_options)[value]
                # The X10 Pro needs an explicit cancellation level. Default to Dynamic.
                cancel = self._cancel_level if self._cancel_level is not None else 3
                level = {0: 0, 1: cancel, 2: 0xff}[mode]
            elif self.active_mode == 2:
                return await self.driver.set_property("sound", "awareness_mode", value)
            else:
                if self.active_mode != 1:
                    raise OfbDriverError("Select noise cancellation before changing its level")
                mode = self.active_mode
                level = reverse_dict(self.cancel_level_options)[value]

            request = HuaweiSppPackage.change_rq(b"\x2b\x04", [(1, bytes([mode, level]))])
            reply = await self.driver.send_package(request)
            if reply.find_param(2) != b"\x00":
                with suppress(TimeoutError, ConnectionError, OfbDriverError):
                    await self.on_init()
                raise OfbDriverError("The earbuds rejected the noise control setting")

            response = await self.driver.send_package(HuaweiSppPackage.read_rq(b"\x2b\x2a", [1, 2]))
            await self.on_package(response)
            state = response.find_param(1)
            if len(state) != 2 or state[1] != mode or (mode == 1 and state[0] != level):
                raise OfbDriverError("The earbuds did not apply the noise control setting")


class _HonorAncCycleHandler(OfbHuaweiActionLongTapSplitHandler):
    # HONOR uses the same Preferred modes as Huawei, but assigns long taps via indexed properties.
    properties = [("action", "noise_control_left")]
    commands = []
    ignore_commands = [CMD_LONG_TAP_SPLIT_WRITE_ANC]
    init_attempt_max = 1

    async def on_init(self):
        reply = await self.driver.send_package(HuaweiSppPackage.read_rq(CMD_LONG_TAP_SPLIT_READ_ANC, [1, 2]))
        left, right = reply.find_param(1), reply.find_param(2)
        current = self._options_anc.get(left[0], "") if len(left) == 1 and left == right else ""
        await self.driver.put_property("action", None, {
            "noise_control_left": current, "noise_control_options": ",".join(self._options_anc.values()),
        }, extend_group=True)
        return current

    async def set_property(self, group: str, prop: str, value: str):
        # AI Space writes one shared cycle to both sides.
        code = reverse_dict(self._options_anc)[value]
        request = HuaweiSppPackage.change_rq(CMD_LONG_TAP_SPLIT_WRITE_ANC, [(1, code), (2, code)])
        with suppress(TimeoutError):
            await self.driver.send_package(request, timeout=2)
        if await self.on_init() != value:
            raise OfbDriverError("The earbuds did not apply the noise control cycle")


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

    variable_tlv_commands = (OfbHonorDualConnectHandler.READ_DEVICES,)

    def __init__(self, address):
        super().__init__(address)
        self._spp_service_port = 1
        self.handlers = [
            OfbHuaweiInfoHandler(),
            OfbHuaweiBatteryHandler(),
            _HonorEarbudsX10ProWearHandler(),
            _HonorEarbudsX10ProAncHandler(),
            OfbHonorPropertiesHandler(),
            _HonorAncCycleHandler(),
            OfbHonorDualConnectHandler(),
            OfbHonorFindEarbudsHandler(),
        ]
