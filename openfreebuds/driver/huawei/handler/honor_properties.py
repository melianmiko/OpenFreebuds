import asyncio

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError
from openfreebuds.utils import reverse_dict
from openfreebuds.utils.logger import create_logger

log = create_logger("OfbHonorPropertiesHandler")

_EQ = {
    0: "equalizer_preset_default",
    1: "equalizer_preset_hardbass",
    2: "equalizer_preset_voices",
    3: "equalizer_preset_treble",
}
_TAP = {
    0: "tap_action_pause",
    1: "tap_action_next",
    2: "tap_action_prev",
    3: "tap_action_assistant",
}
_DOUBLE_TAP = {**_TAP, 4: "tap_action_off"}
_TRIPLE_TAP = {**_TAP, 5: "tap_action_off"}
_LONG_TAP = {0: "tap_action_switch_anc", 1: "tap_action_assistant", 2: "tap_action_off"}
_DOUBLE_TAP_IN_CALL = {0: "tap_action_answer_end", 1: "tap_action_off"}
_LONG_TAP_IN_CALL = {0: "tap_action_reject", 1: "tap_action_off"}

# (Service index, property index, values) from HONOR's T19C service profile.
# The X10 Pro UI profile hides the phone's AI Recording action (triple tap value 4).
_SETTINGS = {
    ("sound", "equalizer_preset"): (3, 5, _EQ),
    ("sound", "awareness_mode"): (3, 6, {0: "normal", 1: "voice_boost"}),
    ("sound", "spatial_audio_mode"): (6, 0, {0: "off", 1: "fixed"}),
    ("config", "auto_pause"): (6, 1, {0: "false", 1: "true"}),
    ("action", "double_tap_in_call"): (4, 0, _DOUBLE_TAP_IN_CALL),
    ("action", "double_tap_left"): (4, 2, _DOUBLE_TAP),
    ("action", "double_tap_right"): (4, 3, _DOUBLE_TAP),
    ("action", "triple_tap_left"): (4, 5, _TRIPLE_TAP),
    ("action", "triple_tap_right"): (4, 6, _TRIPLE_TAP),
    ("action", "long_tap_in_call"): (5, 0, _LONG_TAP_IN_CALL),
    ("action", "long_tap_left"): (5, 1, _LONG_TAP),
    ("action", "long_tap_right"): (5, 2, _LONG_TAP),
}
_KEY_BY_INDEX = {(service, index): key for key, (service, index, _) in _SETTINGS.items()}


async def publish_awareness_level(driver):
    # HONOR reports this setting separately from the ANC mode and cancellation strength.
    sound = await driver.get_property("sound", None) or {}
    if "awareness_mode" in sound and await driver.get_property("anc", "mode") == "awareness":
        await driver.put_property("anc", None, {
            "level": sound["awareness_mode"], "level_options": sound["awareness_mode_options"],
        }, extend_group=True)


class OfbHonorPropertiesHandler(OfbDriverHandlerHuawei):
    """Integer properties for HONOR Earbuds X10 Pro."""

    handler_id = "honor_properties"
    properties = list(_SETTINGS)
    commands = [b"\x01\x3a", b"\x01\x3b"]
    init_timeout = len(_SETTINGS) + 1
    init_attempt_max = 1
    _READ = b"\x01\x3a"
    _WRITE = b"\x01\x39"

    def __init__(self):
        self._lock = asyncio.Lock()
        self._pending_read: tuple[bytes, asyncio.Future[int]] | None = None

    async def on_init(self):
        async with self._lock:
            for (group, prop), (service, index, _) in _SETTINGS.items():
                try:
                    raw_value = await self._read(service, index, timeout=1)
                except (TimeoutError, OfbDriverError):
                    log.debug(f"No usable HONOR property reply for {service}/{index}")
                    continue
                await self._publish(group, prop, raw_value)

    async def set_property(self, group: str, prop: str, value: str):
        service, index, options = _SETTINGS[group, prop]
        desired = reverse_dict(options).get(value)
        if desired is None:
            raise ValueError(f"Invalid value for {prop}: {value}")

        async with self._lock:
            request = HuaweiSppPackage.change_rq(self._WRITE, [
                (1, service.to_bytes(4, "big")),
                (2, index.to_bytes(4, "big")),
                (3, desired.to_bytes(4, "big")),
            ])
            try:
                response = await self.driver.send_package(request)
            except TimeoutError:
                response = None
            actual = await self._read(service, index)
            await self._publish(group, prop, actual)
            if actual != desired or (response is not None and response.find_param(0x7f) != b"\x00\x01\x86\xa0"):
                raise OfbDriverError(f"The earbuds did not apply the {prop} setting")

    async def _read(self, service: int, index: int, timeout: int = 5) -> int:
        # Ask for an integer (tag 5) inside a property record (tag 2).
        record = (
            b"\x02\x0e\x03\x04" + service.to_bytes(4, "big")
            + b"\x04\x04" + index.to_bytes(4, "big") + b"\x05\x00"
        )
        # Reads share a command ID. A late reply for a different property must not complete this read.
        result = asyncio.get_running_loop().create_future()
        self._pending_read = b"\x82\x12" + record[2:-1] + b"\x04", result
        try:
            async with asyncio.timeout(timeout):
                await self.driver.send_package(HuaweiSppPackage(self._READ, [(1, record)]))
                return await result
        finally:
            self._pending_read = None

    async def on_package(self, package: HuaweiSppPackage):
        if package.command_id == self._READ:
            if self._pending_read is not None:
                prefix, result = self._pending_read
                data = package.find_param(0x81)
                if not result.done() and data.startswith(prefix) and len(data) == len(prefix) + 4:
                    result.set_result(int.from_bytes(data[-4:], "big"))
            return

        service, index, value = (package.find_param(tag, tag | 0x80) for tag in (1, 2, 3))
        if not all(len(field) == 4 for field in (service, index, value)):
            return
        key = _KEY_BY_INDEX.get((int.from_bytes(service, "big"), int.from_bytes(index, "big")))
        if key is not None:
            await self._publish(*key, int.from_bytes(value, "big"))

    async def _publish(self, group: str, prop: str, raw_value: int):
        options = _SETTINGS[group, prop][2]
        props = {prop: options.get(raw_value, f"unknown_{raw_value}")}
        prefix = prop.removesuffix("_left").removesuffix("_right")
        props[f"{prefix}_options"] = ",".join(options.values())
        await self.driver.put_property(group, None, props, extend_group=True)
        if prop == "awareness_mode":
            await publish_awareness_level(self.driver)
