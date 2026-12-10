import asyncio

from openfreebuds.driver.generic import OfbDriverHandlerGeneric, OfbDriverSppGeneric
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import FbNotReadyError, OfbPackageChecksumError
from openfreebuds.utils.logger import create_logger

log = create_logger("OfbDriverHuaweiGeneric")


async def _read_exactly(reader, size: int) -> bytes:
    # Both asyncio and the macOS RFCOMM reader may return a short read.
    data = bytearray()
    while len(data) < size:
        chunk = await reader.read(size - len(data))
        if not chunk:
            raise asyncio.IncompleteReadError(bytes(data), size)
        data.extend(chunk)
    return bytes(data)


class OfbHuaweiResponseReceiver(asyncio.Event):
    def __init__(self):
        super().__init__()
        self.package: HuaweiSppPackage | None = None


class OfbDriverHuaweiGeneric(OfbDriverSppGeneric):
    variable_tlv_commands: tuple[bytes, ...] = ()

    def __init__(self, address):
        super().__init__(address)
        self.__pending_responses: dict[bytes, OfbHuaweiResponseReceiver] = {}
        self.__on_package_handlers: dict[bytes, OfbDriverHandlerHuawei] = {}

        # self._spp_service_uuid = "00001101-0000-1000-8000-00805f9b34fb"

        self.handlers: list[OfbDriverHandlerHuawei] = []

    async def start(self):
        await super().start()
        await self._start_all_handlers()

    async def get_health_report(self):
        return {
            **(await super().get_health_report()),
            "spp_port": self._spp_service_port,
            "pending_responses_count": len(self.__pending_responses.values()),
            "handlers": [h.get_report() for h in self.handlers],
        }

    async def _start_all_handlers(self):
        # Bind all handlers
        for handler in self.handlers:
            log.debug(f'Attach handler "{handler.handler_id}"')
            handler.driver = self

            self._add_set_property_handler(handler)
            self._add_on_package_handler(handler)

        # Init all handlers
        for handler in self.handlers:
            try:
                await handler.init()
            except Exception:
                log.exception(f"Init of {handler.handler_id} failed")

    async def stop(self):
        await super().stop()
        self.__on_package_handlers = {}

    async def send_package(self, pkg: HuaweiSppPackage, timeout: int = 5) -> HuaweiSppPackage | None:
        if pkg.response_id == b"":
            return await self._send_nowait(pkg)

        while pkg.response_id in self.__pending_responses:
            log.debug(f"Response read conflict with {pkg.response_id}, wait for parent before continue")
            await self.__pending_responses[pkg.response_id].wait()
            await asyncio.sleep(0.5)

        event = OfbHuaweiResponseReceiver()
        try:
            self.__pending_responses[pkg.response_id] = event
            await self._send_nowait(pkg)
            async with asyncio.timeout(timeout):
                await event.wait()
        finally:
            # Free up awaiter
            self.__pending_responses[pkg.response_id].set()
            del self.__pending_responses[pkg.response_id]
        return event.package

    async def _send_nowait(self, pkg: HuaweiSppPackage):
        if not self._writer:
            raise FbNotReadyError("Can't send package before SPP start")

        log.debug(f"TX {pkg}")
        self._writer.write(pkg.to_bytes())
        await self._writer.drain()

    async def _handle_raw_pkg(self, pkg):
        try:
            pkg = HuaweiSppPackage.from_bytes(
                pkg, variable_tlv_lengths=pkg[4:6] in self.variable_tlv_commands,
            )
            log.debug(f"RX {pkg}")
        except (AssertionError, OfbPackageChecksumError, ValueError):
            log.info(f"Got non-parsable package {pkg.hex()}, ignoring")
            return

        if pkg.command_id in self.__pending_responses:
            self.__pending_responses[pkg.command_id].package = pkg
            self.__pending_responses[pkg.command_id].set()
        elif pkg.command_id in self.__on_package_handlers:
            await self.__on_package_handlers[pkg.command_id].on_package(pkg)
        else:
            log.warn(f"Got unsupported package\n{str(pkg)}")

    async def _loop_recv(self, reader):
        while True:
            try:
                await self.__recv_package(reader)
            except (asyncio.CancelledError, asyncio.IncompleteReadError, OSError):
                log.debug(f"Stop recv loop due to connection failure")
                return
            except Exception:
                log.exception("Unknown exception in recv loop")
                await asyncio.sleep(2)

    async def __recv_package(self, reader):
        prefix = await _read_exactly(reader, 1)
        if prefix != b"\x5a":
            return
        length_bytes = await _read_exactly(reader, 2)
        length = int.from_bytes(length_bytes, byteorder="big")
        body_and_crc = await _read_exactly(reader, length + 2)
        if length >= 3:  # Transport flag and two-byte command, before any TLVs.
            await self._handle_raw_pkg(prefix + length_bytes + body_and_crc)

    def _add_on_package_handler(self, handler):
        for pkg_id in handler.commands:
            self.__on_package_handlers[pkg_id] = handler
        for pkg_id in handler.ignore_commands:
            self.__on_package_handlers[pkg_id] = _empty_handler


class OfbDriverHandlerHuawei(OfbDriverHandlerGeneric):
    handler_id: str = ""
    commands: list[bytes] = []
    ignore_commands: list[bytes] = []
    driver: OfbDriverHuaweiGeneric = None

    init_timeout: int = 3
    init_attempt: int = 0
    init_attempt_max: int = 5
    init_success: bool = False

    def get_report(self):
        return {
            "id": self.handler_id,
            "success": self.init_success,
            "attempts": self.init_attempt,
        }

    async def init(self):
        self.init_attempt = 0
        while self.init_attempt < self.init_attempt_max:
            # noinspection PyBroadException
            try:
                log.debug(f'Init {self.handler_id}, attempt={self.init_attempt}...')
                async with asyncio.timeout(self.init_timeout):
                    await self.on_init()
                break
            except (TimeoutError, ConnectionResetError):
                self.init_attempt += 1
            except Exception:
                log.exception(f"Unknown error on {self.handler_id} init")
                self.init_attempt += 1

        self.init_success = self.init_attempt != self.init_attempt_max
        if not self.init_success:
            log.info(f'Can\'t initialize "{self.handler_id}". Skipping.')

    async def on_init(self):
        pass

    async def on_package(self, package: HuaweiSppPackage):
        pass


_empty_handler = OfbDriverHandlerHuawei()
