from openfreebuds.driver.huawei.constants import CMD_SWIPE_WRITE, CMD_SWIPE_READ
from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.utils import reverse_dict


class OfbHuaweiActionSwipeGestureHandler(OfbDriverHandlerHuawei):
    """
    Swipe gesture config handler
    """

    handler_id = "gesture_swipe"
    commands = [CMD_SWIPE_READ, CMD_SWIPE_WRITE]

    properties = [
        ("action", "swipe_gesture"),
        ("action", "swipe_gesture_left"),
        ("action", "swipe_gesture_right"),
    ]

    def __init__(self, options_map: dict[int, str] | None = None, w_both_ears: bool = False):
        super().__init__()
        self.w_both_ears = w_both_ears
        self._left_code: int | None = None
        self._right_code: int | None = None
        self._options = dict(options_map) if options_map is not None else {
            -1: "tap_action_off",
            0: "tap_action_change_volume",
        }

    async def on_init(self):
        resp = await self.driver.send_package(HuaweiSppPackage.read_rq(CMD_SWIPE_READ, [1, 2]))
        await self.on_package(resp)

    async def on_package(self, package: HuaweiSppPackage):
        if package.command_id != CMD_SWIPE_READ:
            return

        left = package.find_param(1)
        right = package.find_param(2)
        left_decoded = None
        if len(left) == 1:
            self._left_code = int.from_bytes(left, byteorder="big", signed=True)
            left_decoded = self._options.get(self._left_code, self._left_code)
            await self.driver.put_property("action", "swipe_gesture_left", left_decoded)
            # Legacy property kept for compatibility; reports the left-ear value
            await self.driver.put_property("action", "swipe_gesture", left_decoded)
        if len(right) == 1:
            self._right_code = int.from_bytes(right, byteorder="big", signed=True)
            decoded = self._options.get(self._right_code, self._right_code)
            await self.driver.put_property("action", "swipe_gesture_right", decoded)
        elif left_decoded is not None:
            # Some firmware only returns p1 when both sides share the same value; show that value for the right ear so per-side controls stay visible
            self._right_code = self._left_code
            await self.driver.put_property("action", "swipe_gesture_right", left_decoded)
        await self.driver.put_property("action", "swipe_gesture_options", ",".join(self._options.values()))

    async def set_property(self, group: str, prop: str, value):
        code = reverse_dict(self._options)[value]
        if prop == "swipe_gesture_left":
            self._left_code = code
            params = [(1, code)]
        elif prop == "swipe_gesture_right":
            self._right_code = code
            params = [(2, code)]
        else:
            # Legacy property compatibility: write both ears when per-side values are not used
            self._left_code = code
            self._right_code = code
            params = [
                (1, code),
                (2, code),
            ]

        if self.w_both_ears:
            # Official 2.0.7 App always rewrites both ears in one packet:
            #   2b 1e 01 01 <left> 02 01 <right>
            # Unknown side mirrors the known one instead of clobbering it.
            left = self._left_code if self._left_code is not None else self._right_code
            right = self._right_code if self._right_code is not None else self._left_code
            params = [
                (1, code if left is None else left),
                (2, code if right is None else right),
            ]

        pkg = HuaweiSppPackage.change_rq(CMD_SWIPE_WRITE, params)
        await self.driver.send_package(pkg)
        await self.driver.put_property(group, prop, value)
        if prop in ("swipe_gesture_left", "swipe_gesture_right"):
            await self.driver.put_property("action", "swipe_gesture", value)
