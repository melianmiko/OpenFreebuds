import asyncio
from contextlib import suppress

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError

_SIDE_INDEX = {"left": 0, "right": 1}
_INDEX_SIDE = {index: side for side, index in _SIDE_INDEX.items()}
_RING_WRITE = b"\x2b\x5d"
_RING_READ = b"\x2b\x5e"


class OfbHuaweiFindEarbudsHandler(OfbDriverHandlerHuawei):
    """Find earbuds for Huawei models using the 2B5D/2B5E protocol."""

    handler_id = "find_earbuds"
    properties = [("find_earbuds", side) for side in _SIDE_INDEX]
    commands = [_RING_WRITE, _RING_READ]
    init_attempt_max = 1

    def __init__(self):
        self._locks = {side: asyncio.Lock() for side in _SIDE_INDEX}
        self._read_lock = asyncio.Lock()

    async def on_init(self):
        await self.driver.put_property(
            "find_earbuds", None, {side: "false" for side in _SIDE_INDEX}
        )
        for side in _SIDE_INDEX:
            await self._refresh(side)

    async def _refresh(self, side: str):
        async with self._read_lock:
            response = await self.driver.send_package(
                HuaweiSppPackage(
                    _RING_READ,
                    [(1, _SIDE_INDEX[side])],
                    resp=_RING_READ,
                ),
                timeout=1,
            )
            await self.on_package(response)

    async def on_package(self, package):
        if package.command_id != _RING_READ:
            return

        data = package.find_param(2)
        if len(data) != 2 or data[0] not in _INDEX_SIDE or data[1] not in (0, 1):
            return

        await self.driver.put_property(
            "find_earbuds", _INDEX_SIDE[data[0]], "true" if data[1] == 0 else "false"
        )

    async def set_property(self, group: str, prop: str, value: str):
        if value not in ("true", "false"):
            raise ValueError("Expected true or false")
        if prop not in _SIDE_INDEX:
            raise ValueError("Unknown earbud side")

        async with self._locks[prop]:
            # Keep Stop available if the command takes effect but its reply is lost.
            await self.driver.put_property(group, prop, "unknown")
            request = HuaweiSppPackage.change_rq_nowait(
                _RING_WRITE,
                [(1, bytes([_SIDE_INDEX[prop], 0 if value == "true" else 1]))],
            )
            await self.driver.send_package(request)

            with suppress(TimeoutError):
                await self._refresh(prop)
            if await self.driver.get_property(group, prop) != value:
                raise OfbDriverError("The earbuds did not confirm the ring state")
