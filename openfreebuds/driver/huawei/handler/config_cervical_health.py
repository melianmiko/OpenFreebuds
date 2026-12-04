import json

from openfreebuds.driver.huawei.constants import (
    CMD_CERVICAL_ABILITY_QUERY,
    CMD_CERVICAL_DATA_HEARTBEAT,
    CMD_CERVICAL_DATA_HEAD,
    CMD_CERVICAL_DATA_SWITCH,
    CMD_CERVICAL_HISTORY_DATA,
    CMD_CERVICAL_HISTORY_DELETE,
    CMD_CERVICAL_HISTORY_SWITCH,
    CMD_CERVICAL_REDUCE,
    CMD_CERVICAL_SWITCH_QUERY,
    CMD_CERVICAL_SWITCH_WRITE,
)
from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.utils.logger import create_logger

log = create_logger("OfbHuaweiCervicalHealthHandler")

# Official command names (Command class) for the posture stream. The service
# byte is 0x2B; the exact data-frame layout is not documented and is captured
# raw for analysis.
_DATA_COMMANDS = (
    CMD_CERVICAL_DATA_SWITCH,
    CMD_CERVICAL_DATA_HEARTBEAT,
    CMD_CERVICAL_DATA_HEAD,
    CMD_CERVICAL_HISTORY_SWITCH,
    CMD_CERVICAL_HISTORY_DATA,
    CMD_CERVICAL_REDUCE,
    CMD_CERVICAL_HISTORY_DELETE,
)
_PARAM_STATE = 1


def _build_switch_rq():
    return HuaweiSppPackage.change_rq(CMD_CERVICAL_SWITCH_QUERY, [
        (_PARAM_STATE, b""),
    ])


def _build_set_rq(enabled: bool):
    return HuaweiSppPackage.change_rq(CMD_CERVICAL_SWITCH_WRITE, [
        (_PARAM_STATE, 1 if enabled else 0),
    ])


class OfbHuaweiCervicalHealthHandler(OfbDriverHandlerHuawei):
    """Experimental cervical-health / posture stream support for Eyewear 2.

    The official app talks to a separate phone plugin for the actual assessment,
    but the glasses still expose the posture command set on SPP. This handler
    probes the ability and switch commands, exposes the switch, and records
    every posture frame verbatim so the payload layout can be reverse-engineered
    from a real capture.
    """

    handler_id = "config_cervical_health"
    commands = [
        CMD_CERVICAL_ABILITY_QUERY,
        CMD_CERVICAL_SWITCH_QUERY,
        CMD_CERVICAL_SWITCH_WRITE,
        *_DATA_COMMANDS,
    ]
    init_timeout = 3
    init_attempt_max = 1
    properties = [
        ("health", "cervical_supported"),
        ("health", "cervical_enabled"),
        ("health", "cervical_frame_count"),
        ("health", "cervical_last_frame"),
    ]

    def __init__(self):
        self.supported: bool = False
        self.enabled: bool | None = None
        self.frame_count: int = 0

    async def on_init(self):
        self.supported = False
        self.enabled = None
        self.frame_count = 0

        # Only the switch query is probed here: it keeps connection setup short
        # when the device ignores the whole command family.
        try:
            state = await self.driver.send_package(_build_switch_rq(), timeout=1)
        except TimeoutError:
            state = None
        if state is not None:
            await self.on_package(state)

        if not self.supported:
            log.info("Device didn't answer cervical-health commands, hiding the section")
            await self.driver.put_property("health", "cervical_supported", "false")

    async def _publish_state(self):
        values = {
            "cervical_supported": "true",
            "cervical_frame_count": str(self.frame_count),
        }
        if self.enabled is not None:
            values["cervical_enabled"] = json.dumps(self.enabled)
        await self.driver.put_property("health", None, values, extend_group=True)

    async def on_package(self, package: HuaweiSppPackage):
        if package is None:
            return

        if package.command_id == CMD_CERVICAL_ABILITY_QUERY:
            self.supported = True
            await self._publish_state()
            return

        if package.command_id == CMD_CERVICAL_SWITCH_QUERY:
            state = package.find_param(_PARAM_STATE)
            if len(state) == 1:
                self.supported = True
                self.enabled = state[0] != 0
                await self._publish_state()
            return

        if package.command_id in _DATA_COMMANDS:
            self.frame_count += 1
            raw = package.to_bytes().hex()
            log.info(f"Cervical frame #{self.frame_count} cmd={package.command_id.hex()} raw={raw}")
            await self.driver.put_property("health", None, {
                "cervical_frame_count": str(self.frame_count),
                "cervical_last_frame": raw,
            }, extend_group=True)

    async def set_property(self, group: str, prop: str, value: str):
        if prop != "cervical_enabled":
            log.warning(f"Property {group}//{prop} is read-only, ignoring write")
            return False

        if not self.supported:
            log.warning("Device doesn't support cervical health, ignoring write")
            return False

        try:
            resp = await self.driver.send_package(_build_set_rq(value == "true"), timeout=3)
        except TimeoutError:
            resp = None
        if resp is None:
            log.warning("No response to cervical-health switch write")
            return False

        try:
            resp = await self.driver.send_package(_build_switch_rq(), timeout=2)
        except TimeoutError:
            resp = None
        if resp is not None:
            await self.on_package(resp)
        return True
