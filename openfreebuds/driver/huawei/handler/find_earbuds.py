import asyncio

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError

_SIDES = {"left": 1, "right": 2}
_READ_STATUS = b"\x2b\x76"
_STATUS_NOTIFICATION = b"\x2b\x77"


class OfbHonorFindEarbudsHandler(OfbDriverHandlerHuawei):
    """Ring either connected HONOR earbud over Bluetooth."""

    handler_id = "find_earbuds"
    properties = [("find_earbuds", side) for side in _SIDES]
    commands = [_READ_STATUS, _STATUS_NOTIFICATION]

    def __init__(self):
        self._lock = asyncio.Lock()
        self._pending_read: tuple[asyncio.Future[dict[str, str]], str | None] | None = None

    async def on_init(self):
        async with self._lock:
            await self._read_ring_state()

    async def set_property(self, group: str, prop: str, value: str):
        if value not in ("true", "false"):
            raise ValueError("Earbud ringing requires true or false")
        side = _SIDES[prop]
        ringing = value == "true"
        async with self._lock:
            if ringing:
                connection = await self.driver.send_package(HuaweiSppPackage.read_rq(b"\x2b\x74", [1]))
                if connection.find_param(side) != b"\x01":
                    raise OfbDriverError("The selected earbud is not connected")
                wear = await self.driver.send_package(HuaweiSppPackage.read_rq(b"\x2b\x25", [1, 2]))
                if wear.find_param(side) != b"\x00":
                    raise OfbDriverError("Remove the selected earbud before ringing it")

            package = HuaweiSppPackage.change_rq(b"\x2b\x73", [(1, side), (2, int(ringing))])
            try:
                reply = await self.driver.send_package(package, timeout=2)
            except TimeoutError:
                # The ring may have started even if its acknowledgement was lost.
                reply = None
            except (OfbDriverError, OSError, asyncio.CancelledError):
                await self.driver.put_property("find_earbuds", prop, "unknown")
                raise
            actual = await self._read_ring_state(attempted_side=prop)
            if actual.get(prop) != value or (reply is not None and reply.find_param(0x7f) != b"\0" * 4):
                raise OfbDriverError("The earbuds did not confirm the requested ring state")

    async def _read_ring_state(self, *, attempted_side: str | None = None):
        # Handle replies and notifications in receive order so an older reply cannot overwrite a notification.
        result = asyncio.get_running_loop().create_future()
        self._pending_read = result, attempted_side
        try:
            async with asyncio.timeout(2):
                await self.driver.send_package(HuaweiSppPackage(_READ_STATUS, [(1, b"")]))
                return await result
        except (OfbDriverError, OSError, asyncio.CancelledError):
            if attempted_side is None:
                await self._publish_snapshot({})
            else:
                await self.driver.put_property("find_earbuds", attempted_side, "unknown")
            raise
        finally:
            self._pending_read = None

    @staticmethod
    def _parse_ring_state(package: HuaweiSppPackage):
        state = {}
        for name, side in _SIDES.items():
            field = package.find_param(side)
            if field in (b"\x00", b"\x01"):
                state[name] = "true" if field == b"\x01" else "false"
        return state

    async def _publish_snapshot(self, state: dict[str, str], *, attempted_side: str | None = None):
        previous = await self.driver.get_property("find_earbuds", None) or {}
        state = state.copy()
        # Keep Stop available for any side that might still be ringing. Drop other stale values.
        for side in _SIDES:
            if side == attempted_side or previous.get(side) in ("true", "unknown"):
                state.setdefault(side, "unknown")
        await self.driver.put_property("find_earbuds", None, state)

    async def on_package(self, package: HuaweiSppPackage):
        state = self._parse_ring_state(package)
        if package.command_id == _STATUS_NOTIFICATION:
            if not state:
                return
            await self.driver.put_property("find_earbuds", None, state, extend_group=True)
        elif self._pending_read is not None:
            result, attempted_side = self._pending_read
            if not result.done():
                await self._publish_snapshot(state, attempted_side=attempted_side)
                if not result.done():
                    result.set_result(state)
