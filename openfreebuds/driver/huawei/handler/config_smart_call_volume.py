import json

from openfreebuds.driver.huawei.constants import (
    CMD_SMART_CALL_VOLUME_QUERY,
    CMD_SMART_CALL_VOLUME_WRITE,
)
from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.utils.logger import create_logger

log = create_logger("OfbHuaweiSmartCallVolumeHandler")

# Official SmartCallVolumeApi payloads (tag smart_call_volume):
#   query state  2b 23 01 00 -> 2b 23 01 01 <0/1>
#   write state  2b 22 01 01 <0/1>
_PARAM_STATE = 1


def _build_state_rq():
    return HuaweiSppPackage.change_rq(CMD_SMART_CALL_VOLUME_QUERY, [
        (_PARAM_STATE, b""),
    ])


def _build_set_rq(enabled: bool):
    return HuaweiSppPackage.change_rq(CMD_SMART_CALL_VOLUME_WRITE, [
        (_PARAM_STATE, 1 if enabled else 0),
    ])


class OfbHuaweiSmartCallVolumeHandler(OfbDriverHandlerHuawei):
    """Quiet-environment volume reduction (official tag smart_call_volume).

    The official app exposes this switch only for the Eyewear family; the
    state lives behind 0x2B23 (read) and 0x2B22 (write). Support is decided by
    the device response, so the handler can be mounted defensively.
    """

    handler_id = "config_smart_call_volume"
    commands = [
        CMD_SMART_CALL_VOLUME_QUERY,
        CMD_SMART_CALL_VOLUME_WRITE,
    ]
    init_timeout = 1
    init_attempt_max = 2
    properties = [
        ("sound", "smart_call_volume"),
        ("sound", "smart_call_volume_supported"),
    ]

    def __init__(self):
        self.supported: bool = False

    async def on_init(self):
        self.supported = False
        resp = await self.driver.send_package(_build_state_rq())
        if resp is not None:
            await self.on_package(resp)
        if not self.supported:
            await self.driver.put_property("sound", "smart_call_volume_supported", "false")

    async def _update_state(self, enabled: bool):
        self.supported = True
        await self.driver.put_property("sound", None, {
            "smart_call_volume_supported": "true",
            "smart_call_volume": json.dumps(enabled),
        }, extend_group=True)

    async def on_package(self, package: HuaweiSppPackage):
        if package is None:
            return
        if package.command_id != CMD_SMART_CALL_VOLUME_QUERY:
            return

        state = package.find_param(_PARAM_STATE)
        if len(state) == 1:
            await self._update_state(state[0] != 0)

    async def set_property(self, group: str, prop: str, value: str):
        if prop != "smart_call_volume":
            log.warning(f"Property {group}//{prop} is read-only, ignoring write")
            return False

        if not self.supported:
            log.warning("Device doesn't support quiet-environment volume reduction, ignoring write")
            return False

        resp = await self.driver.send_package(_build_set_rq(value == "true"))
        if resp is None:
            log.warning("No response to quiet-environment volume write")
            return False

        resp = await self.driver.send_package(_build_state_rq())
        if resp is not None:
            await self.on_package(resp)
        return True
