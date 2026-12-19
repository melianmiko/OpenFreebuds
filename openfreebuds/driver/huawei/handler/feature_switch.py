import json

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage

CMD_FEATURE_SWITCH = b"\x2b\xb4"


class OfbHuaweiFeatureSwitchHandler(OfbDriverHandlerHuawei):
    """Boolean feature switch handler using command 2BB4."""

    handler_id = "feature_switch"
    commands = [CMD_FEATURE_SWITCH]

    def __init__(self, features: dict[str, int]):
        self.features = features
        self.feature_by_id = {fid: prop for prop, fid in features.items()}
        self.properties = [("config", prop) for prop in features]

    async def on_init(self):
        for fid in self.features.values():
            resp = await self.driver.send_package(
                HuaweiSppPackage(CMD_FEATURE_SWITCH, [(1, fid), (2, b"")], resp=CMD_FEATURE_SWITCH)
            )
            await self.on_package(resp)

    async def on_package(self, package: HuaweiSppPackage):
        if package.command_id != CMD_FEATURE_SWITCH:
            return
        fid_raw = package.find_param(1)
        state_raw = package.find_param(2)
        if len(fid_raw) != 1 or len(state_raw) != 1:
            return

        prop = self.feature_by_id.get(fid_raw[0])
        if prop is not None:
            await self.driver.put_property("config", prop, json.dumps(state_raw[0] == 1))

    async def set_property(self, group: str, prop: str, value):
        fid = self.features.get(prop)
        if fid is None:
            return
        enabled = json.loads(value) if isinstance(value, str) else bool(value)
        pkg = HuaweiSppPackage.change_rq(CMD_FEATURE_SWITCH, [(1, fid), (2, 1 if enabled else 0)])
        await self.driver.send_package(pkg)
        await self.driver.put_property(group, prop, json.dumps(enabled))
