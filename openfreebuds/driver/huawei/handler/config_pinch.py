from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage

# slot: index of the pinch gesture, enabled code and the action name shown in UI.
# Protocol data captured from Huawei AI Life on FreeBuds 7 (write frame 2B92).
_PINCH_ACTIONS = {
    "pinch_play_pause": (0x00, 0x02, "tap_action_pause"),
    "pinch_next": (0x01, 0x04, "tap_action_next"),
    "pinch_prev": (0x02, 0x03, "tap_action_prev"),
}

_PINCH_CONTEXT_MEDIA = 0x02
_PINCH_DISABLED = 0xFF


class OfbHuaweiPinchGestureHandler(OfbDriverHandlerHuawei):
    """
    Pinch gesture toggles (once = play/pause, twice = next, three times = prev).

    FreeBuds 7 does not expose readable state for these toggles, so the driver
    publishes the last known/assumed state and only writes on change.
    """
    handler_id = "gesture_pinch"
    commands = [b"\x2b\x93"]
    ignore_commands = [b"\x2b\x92"]
    properties = [("action", prop) for prop in _PINCH_ACTIONS]

    async def on_init(self):
        for prop, (slot, enabled_value, action_key) in _PINCH_ACTIONS.items():
            await self.driver.put_property("action", f"{prop}_options",
                                           f"{action_key},tap_action_off")
            await self.driver.put_property("action", prop, action_key)

    async def set_property(self, group: str, prop: str, value):
        if prop not in _PINCH_ACTIONS:
            return

        slot, enabled_value, action_key = _PINCH_ACTIONS[prop]
        action = enabled_value if value == action_key else _PINCH_DISABLED
        pkg = HuaweiSppPackage.change_rq_nowait(b"\x2b\x92", [
            (1, bytes([slot])),
            (2, bytes([_PINCH_CONTEXT_MEDIA])),
            (3, bytes([action])),
            (4, bytes([action])),
        ])
        await self.driver.send_package(pkg)
        await self.driver.put_property(group, prop, value)
