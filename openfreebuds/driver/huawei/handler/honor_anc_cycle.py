import asyncio

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError, OfbError


class OfbHonorAncCycleHandler(OfbDriverHandlerHuawei):
    """Shared long-press noise-control cycle on the HONOR Earbuds X10 Pro."""

    handler_id = "honor_anc_cycle"
    properties = [("action", "noise_control_left")]
    init_attempt_max = 1

    _READ = b"\x2b\x19"
    _WRITE = b"\x2b\x18"
    ignore_commands = [_WRITE]  # Extra write replies can arrive after the readback.
    _OPTIONS = {
        "noise_control_off_on": b"\x01",
        "noise_control_off_on_aw": b"\x02",
        "noise_control_on_aw": b"\x03",
        "noise_control_off_aw": b"\x04",
    }

    def __init__(self):
        self._lock = asyncio.Lock()

    async def on_init(self):
        async with self._lock:
            await self._refresh()

    async def set_property(self, group: str, prop: str, value: str):
        desired = self._OPTIONS.get(value)
        if desired is None:
            raise ValueError(f"Invalid noise control cycle: {value}")

        async with self._lock:
            # AI Space writes the shared setting to both earbuds in one request.
            request = HuaweiSppPackage.change_rq(self._WRITE, [(1, desired), (2, desired)])
            try:
                await self.driver.send_package(request, timeout=3)
            except TimeoutError:
                # The readback can confirm a write even if its reply was lost.
                pass
            except (OfbError, OSError):
                await self.driver.put_property("action", "noise_control_left", "")
                raise
            if await self._refresh() != value:
                raise OfbDriverError("The earbuds did not apply the noise control cycle")

    async def _refresh(self) -> str:
        try:
            request = HuaweiSppPackage.read_rq(self._READ, [1, 2])
            reply = await self.driver.send_package(request, timeout=2)
            left, right = reply.find_param(1), reply.find_param(2)
            if left not in self._OPTIONS.values() or right not in self._OPTIONS.values():
                raise OfbDriverError("The earbuds did not report both noise control cycles")
        except (OfbError, OSError):
            await self.driver.put_property("action", "noise_control_left", "")
            raise

        # The shared control has no selected option if the earbuds report different cycles.
        current = next((name for name, code in self._OPTIONS.items() if code == left == right), "")
        await self.driver.put_property("action", None, {
            "noise_control_left": current,
            "noise_control_options": ",".join(self._OPTIONS),
        }, extend_group=True)
        return current
