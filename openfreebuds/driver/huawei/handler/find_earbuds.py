import asyncio
from contextlib import suppress

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.handler.state_in_ear import CMD_TWS_WEAR_STATE_READ
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError

_SIDES = {"left": 1, "right": 2}
_STATUS = b"\x2b\x76"


class OfbHonorFindEarbudsHandler(OfbDriverHandlerHuawei):
    handler_id = "find_earbuds"
    properties = [("find_earbuds", side) for side in _SIDES]
    commands = [_STATUS, b"\x2b\x77"]
    init_attempt_max = 1

    def __init__(self):
        self._locks = {side: asyncio.Lock() for side in _SIDES}
        self._read_lock = asyncio.Lock()
        self._received = asyncio.Event()

    async def on_init(self):
        await self.driver.put_property("find_earbuds", None, await self._unconfirmed())
        await self._refresh()

    async def _unconfirmed(self):
        previous = await self.driver.get_property("find_earbuds", None) or {}
        return {side: "unknown" for side, state in previous.items() if state != "false"}

    async def _refresh(self):
        # Process replies and notifications in receive order, even in the same Bluetooth read.
        async with self._read_lock, asyncio.timeout(1):
            self._received.clear()
            await self.driver.send_package(HuaweiSppPackage(_STATUS, [(1, b"")]))
            await self._received.wait()

    async def on_package(self, package):
        snapshot = package.command_id == _STATUS
        state = await self._unconfirmed() if snapshot else {}
        for side, tag in _SIDES.items():
            value = package.find_param(tag)
            if value in (b"\x00", b"\x01"):
                state[side] = "true" if value == b"\x01" else "false"
        await self.driver.put_property("find_earbuds", None, state, extend_group=not snapshot)
        if snapshot:
            self._received.set()

    async def set_property(self, group: str, prop: str, value: str):
        if value not in ("true", "false"):
            raise ValueError("Expected true or false")
        side = _SIDES[prop]
        # Checking one earbud must not block Stop on the other.
        async with self._locks[prop]:
            if value == "true":
                connection = await self.driver.send_package(HuaweiSppPackage.read_rq(b"\x2b\x74", [1]))
                if connection.find_param(side) != b"\x01":
                    raise OfbDriverError("The selected earbud is not connected")
                wear = await self.driver.send_package(HuaweiSppPackage.read_rq(CMD_TWS_WEAR_STATE_READ, [1, 2]))
                if wear.find_param(side) != b"\x00":
                    raise OfbDriverError("Remove the selected earbud before ringing it")

            # Keep Stop available if the command takes effect but its reply is lost.
            await self.driver.put_property(group, prop, "unknown")
            request = HuaweiSppPackage.change_rq(b"\x2b\x73", [(1, side), (2, int(value == "true"))])
            with suppress(TimeoutError):
                await self.driver.send_package(request, timeout=1)
            # A notification can confirm the change even if the status read times out.
            with suppress(TimeoutError):
                await self._refresh()
            if await self.driver.get_property(group, prop) != value:
                raise OfbDriverError("The earbuds did not confirm the ring state")
