from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.utils import reverse_dict

CMD_FEATURE_SWITCH = b"\x2b\xb4"
SPATIAL_AUDIO_FEATURE_ID = 24


class OfbHuaweiSpatialAudioHandler(OfbDriverHandlerHuawei):
    """Spatial audio mode and sound effect handler (2BB4, feature 0x18)."""

    handler_id = "spatial_audio"
    commands = [CMD_FEATURE_SWITCH]
    properties = [
        ("sound", "spatial_audio_mode"),
        ("sound", "spatial_audio_effect"),
    ]

    def __init__(self):
        self.mode_options = {
            0: "off",
            2: "fixed",
            1: "head_tracking",
        }
        self.effect_options = {
            0: "default",
            1: "theater",
            2: "cinema",
            3: "concert_hall",
        }

    async def on_init(self):
        resp = await self.driver.send_package(
            HuaweiSppPackage(
                CMD_FEATURE_SWITCH,
                [(1, SPATIAL_AUDIO_FEATURE_ID), (2, b""), (3, b"")],
                resp=CMD_FEATURE_SWITCH,
            )
        )
        await self.on_package(resp)

    async def on_package(self, package: HuaweiSppPackage):
        if package.command_id != CMD_FEATURE_SWITCH:
            return
        fid_raw = package.find_param(1)
        if len(fid_raw) != 1 or fid_raw[0] != SPATIAL_AUDIO_FEATURE_ID:
            return

        new_props = {}
        mode_raw = package.find_param(2)
        if len(mode_raw) == 1:
            new_props["spatial_audio_mode"] = self.mode_options.get(mode_raw[0], mode_raw[0])
            new_props["spatial_audio_mode_options"] = ",".join(self.mode_options.values())

        effect_raw = package.find_param(3)
        if len(effect_raw) == 1:
            new_props["spatial_audio_effect"] = self.effect_options.get(effect_raw[0], effect_raw[0])
            new_props["spatial_audio_effect_options"] = ",".join(self.effect_options.values())

        if new_props:
            await self.driver.put_property("sound", None, new_props, extend_group=True)

    async def set_property(self, group: str, prop: str, value):
        if prop == "spatial_audio_mode":
            param_id = 2
            code = reverse_dict(self.mode_options)[value]
        elif prop == "spatial_audio_effect":
            param_id = 3
            code = reverse_dict(self.effect_options)[value]
        else:
            return

        pkg = HuaweiSppPackage.change_rq(
            CMD_FEATURE_SWITCH,
            [(1, SPATIAL_AUDIO_FEATURE_ID), (param_id, code)],
        )
        await self.driver.send_package(pkg)
        await self.driver.put_property(group, prop, value)
