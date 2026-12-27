import json

from openfreebuds.driver.huawei.constants import CMD_LONG_TAP_SPLIT_WRITE_ANC, CMD_LONG_TAP_SPLIT_WRITE_BASE
from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei, OfbDriverHuaweiGeneric
from openfreebuds.driver.huawei.handler import (
    OfbHuaweiActionDoubleTapHandler,
    OfbHuaweiActionLongTapSplitHandler,
    OfbHuaweiAncHandler,
    OfbHuaweiBatteryHandler,
    OfbHuaweiConfigAutoPauseHandler,
    OfbHuaweiInfoHandler,
    OfbHuaweiStateInEarHandler,
)
from openfreebuds.driver.huawei.handler.dual_connect.honor import OfbHonorDualConnectHandler
from openfreebuds.driver.huawei.handler.find_earbuds import OfbHonorFindEarbudsHandler
from openfreebuds.driver.huawei.handler.state_in_ear import CMD_TWS_WEAR_STATE_READ
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError
from openfreebuds.utils import reverse_dict

_RESULT_OK = b"\x00\x01\x86\xa0"


class _HonorEarbuds3ProAncHandler(OfbHuaweiAncHandler):
    def __init__(self):
        super().__init__(w_cancel_lvl=True)
        # HONOR swaps Huawei's first two levels.
        self.cancel_level_options = {0: "comfort", 1: "normal", 2: "ultra", 3: "dynamic"}
        self._cancel_level = 3

    async def on_package(self, pkg: HuaweiSppPackage):
        state = pkg.find_param(1)
        # The level is always reported as 0 while cancellation is off.
        if len(state) == 2 and state[1] == 1 and state[0] in self.cancel_level_options:
            self._cancel_level = state[0]
        await super().on_package(pkg)

    async def set_property(self, group: str, prop: str, value: str):
        if prop == "mode":
            mode = reverse_dict(self.mode_options)[value]
            level = self._cancel_level
        elif self.active_mode == 1:
            mode = self.active_mode
            level = reverse_dict(self.cancel_level_options)[value]
        else:
            raise OfbDriverError("Select noise cancellation before changing its level")

        # Always send a real level: the earbuds store Huawei's 0xFF ("keep") as is.
        reply = await self.driver.send_package(HuaweiSppPackage.change_rq(b"\x2b\x04", [(1, bytes([mode, level]))]))
        await self.on_init()
        if reply.find_param(2) != b"\x00":
            raise OfbDriverError("The earbuds rejected the noise control setting")


class _HonorEarbuds3ProWearHandler(OfbHuaweiStateInEarHandler):
    def __init__(self):
        super().__init__(w_read=True)

    async def on_package(self, package: HuaweiSppPackage):
        if package.command_id == CMD_TWS_WEAR_STATE_READ:
            await super().on_package(package)
        elif package.find_param(8, 9):
            # Each notification covers one earbud only, so ask for both.
            await self.driver.send_package(HuaweiSppPackage(CMD_TWS_WEAR_STATE_READ, [(1, b""), (2, b"")]))


class _HonorEarbuds3ProLongTapHandler(OfbHuaweiActionLongTapSplitHandler):
    """Both earbuds share the long tap action and the noise control cycle."""

    properties = [("action", "long_tap_left"), ("action", "noise_control_left")]

    async def set_property(self, group: str, prop: str, value: str):
        if prop == "long_tap_left":
            code = reverse_dict(self._options_lt)[value]
            request = HuaweiSppPackage.change_rq(CMD_LONG_TAP_SPLIT_WRITE_BASE, [(1, code), (2, -1)])
        else:
            code = reverse_dict(self._options_anc)[value]
            request = HuaweiSppPackage.change_rq(CMD_LONG_TAP_SPLIT_WRITE_ANC, [(1, code), (2, code)])
        await self.driver.send_package(request)
        await self.on_init()
        if await self.driver.get_property(group, prop) != value:
            raise OfbDriverError(f"The earbuds did not apply the {prop} setting")


class _HonorConversationAwarenessHandler(OfbDriverHandlerHuawei):
    """AI Awareness Mode in HONOR AI Space."""

    handler_id = "conversation_awareness"
    properties = [("config", "conversation_awareness")]
    READ = b"\x2b\x68"
    WRITE = b"\x2b\x69"
    NOTIFY = b"\x2b\x6a"
    commands = [READ, NOTIFY]

    async def on_init(self):
        await self.on_package(await self.driver.send_package(HuaweiSppPackage.read_rq(self.READ, [1])))

    async def on_package(self, package: HuaweiSppPackage):
        value = package.find_param(1)
        if len(value) == 1:
            await self.driver.put_property("config", "conversation_awareness", json.dumps(value == b"\x01"))

    async def set_property(self, group: str, prop: str, value: str):
        reply = await self.driver.send_package(HuaweiSppPackage.change_rq(self.WRITE, [(1, int(value == "true"))]))
        await self.on_init()
        if reply.find_param(127) != _RESULT_OK:
            raise OfbDriverError("The earbuds rejected the conversation awareness setting")


class _HonorEarbuds3ProDualConnectHandler(OfbHonorDualConnectHandler):
    async def _read_devices(self):
        devices, current = await super()._read_devices()
        for row in devices.values():
            row["can_unpair"] = False  # Not tested on this model.
        return devices, current


class OfbDriverHonorEarbuds3Pro(OfbDriverHuaweiGeneric):
    """HONOR Earbuds 3 Pro (IRO-T10)"""

    variable_tlv_commands = (OfbHonorDualConnectHandler.READ_DEVICES,)

    def __init__(self, address):
        super().__init__(address)
        self.handlers = [
            OfbHuaweiInfoHandler(),
            OfbHuaweiBatteryHandler(),
            _HonorEarbuds3ProWearHandler(),
            _HonorEarbuds3ProAncHandler(),
            OfbHuaweiConfigAutoPauseHandler(),
            _HonorConversationAwarenessHandler(),
            OfbHuaweiActionDoubleTapHandler(),
            _HonorEarbuds3ProLongTapHandler(w_right=False),
            _HonorEarbuds3ProDualConnectHandler(),
            OfbHonorFindEarbudsHandler(),
        ]
