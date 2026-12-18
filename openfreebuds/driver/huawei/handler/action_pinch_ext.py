from dataclasses import dataclass

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.utils import reverse_dict

CMD_PINCH_EXT_READ = b"\x2b\x93"
CMD_PINCH_EXT_WRITE = b"\x2b\x92"


@dataclass(frozen=True)
class HuaweiPinchSpec:
    """Configuration descriptor for a single pinch gesture slot."""

    prop_prefix: str
    gesture_type: int
    scene: int
    options: dict[int, str]
    w_right: bool = True
    shared: bool = False


class OfbHuaweiActionPinchExtHandler(OfbDriverHandlerHuawei):
    """Pinch-and-hold and in-call pinch gesture handler (2B93/2B92)."""

    handler_id = "gesture_pinch_ext"
    commands = [CMD_PINCH_EXT_READ, CMD_PINCH_EXT_WRITE]

    def __init__(self, specs: list[HuaweiPinchSpec]):
        self.specs = specs
        self.properties = []
        for spec in specs:
            if spec.shared:
                self.properties.append(("action", spec.prop_prefix))
            else:
                self.properties.append(("action", f"{spec.prop_prefix}_left"))
                if spec.w_right:
                    self.properties.append(("action", f"{spec.prop_prefix}_right"))

    async def on_init(self):
        for spec in self.specs:
            resp = await self.driver.send_package(self._read_package(spec))
            await self.on_package(resp)

    async def on_package(self, package: HuaweiSppPackage):
        if package.command_id != CMD_PINCH_EXT_READ:
            return
        spec = self._spec_from_package(package)
        if spec is None:
            return

        left = package.find_param(3)
        right = package.find_param(4)
        if spec.shared:
            raw = left if len(left) == 1 else right
            if len(raw) == 1:
                await self._put_value(spec, spec.prop_prefix, raw)
        else:
            if len(left) == 1:
                await self._put_value(spec, f"{spec.prop_prefix}_left", left)
            if len(right) == 1 and spec.w_right:
                await self._put_value(spec, f"{spec.prop_prefix}_right", right)

        await self.driver.put_property(
            "action", f"{spec.prop_prefix}_options", ",".join(spec.options.values())
        )

    async def set_property(self, group: str, prop: str, value):
        spec = self._spec_for_prop(prop)
        if spec is None:
            return

        code = reverse_dict(spec.options)[value]
        if spec.shared:
            param_values = [(3, code), (4, code)]
        elif prop == f"{spec.prop_prefix}_left":
            param_values = [(3, code)]
        elif prop == f"{spec.prop_prefix}_right":
            param_values = [(4, code)]
        else:
            return

        pkg = HuaweiSppPackage.change_rq(
            CMD_PINCH_EXT_WRITE,
            [(1, spec.gesture_type), (2, spec.scene), *param_values],
        )
        await self.driver.send_package(pkg)
        await self.driver.put_property(group, prop, value)

    async def _put_value(self, spec: HuaweiPinchSpec, prop: str, raw: bytes):
        code = int.from_bytes(raw, byteorder="big", signed=True)
        await self.driver.put_property("action", prop, spec.options.get(code, code))

    @staticmethod
    def _read_package(spec: HuaweiPinchSpec) -> HuaweiSppPackage:
        return HuaweiSppPackage(
            CMD_PINCH_EXT_READ,
            [(1, spec.gesture_type), (2, spec.scene)],
            resp=CMD_PINCH_EXT_READ,
        )

    @staticmethod
    def _matches_spec(package: HuaweiSppPackage, spec: HuaweiPinchSpec) -> bool:
        return (
            package.command_id == CMD_PINCH_EXT_READ
            and package.find_param(1) == bytes([spec.gesture_type])
            and package.find_param(2) == bytes([spec.scene])
        )

    def _spec_from_package(self, package: HuaweiSppPackage) -> HuaweiPinchSpec | None:
        return next((s for s in self.specs if self._matches_spec(package, s)), None)

    def _spec_for_prop(self, prop: str) -> HuaweiPinchSpec | None:
        for spec in self.specs:
            if prop in (spec.prop_prefix, f"{spec.prop_prefix}_left", f"{spec.prop_prefix}_right"):
                return spec
        return None
