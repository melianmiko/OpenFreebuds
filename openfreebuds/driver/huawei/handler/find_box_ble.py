"""Charging-case find handler: find the case over BLE, authenticate, ring it (0x2B5D side=3).

The case MAC comes from the earbuds' device-info param 27 and its salt from SPP,
so this handler is only useful while the earbuds are connected to OpenFreebuds.
"""
import asyncio
import os

from openfreebuds.driver.generic.ble_transport import (
    BleakBleTransport,
    OfbBleConnection,
    OfbBleTransport,
)
from openfreebuds.driver.huawei.box_find import (
    BOX_ADV_SERVICE_UUID,
    BOX_BATTERY_MAX,
    BOX_RX_UUID,
    BOX_SERVICE_UUID,
    BOX_TX_UUID,
    INFO_COMMAND,
    INFO_PARAM_BOX_MAC,
    BoxAdvertisement,
    auth_succeeded,
    build_auth_rq,
    build_box_ring_rq,
    build_box_state_rq,
    build_salt_rq,
    decode_mac,
    normalize_mac,
    parse_box_adv,
    parse_box_mac_info,
    parse_box_state,
)
from openfreebuds.driver.huawei.constants import (
    CMD_FIND_AUTH,
    CMD_FIND_EARBUD_SET,
    CMD_FIND_EARBUD_STATE,
    FIND_EARBUD_STATE_RING,
    FIND_EARBUD_STATE_STOP,
)
from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.utils.logger import create_logger

log = create_logger("OfbHuaweiFindBoxHandler")

MAX_RING_SECONDS = 60
AUTH_ATTEMPTS = 3
AUTH_WAIT_SECONDS = 1.5
CONNECT_SCAN_SECONDS = 5.0
SCAN_WINDOW_SECONDS = 3.0
SCAN_INTERVAL_SECONDS = 20.0
STALE_AFTER_MISSES = 3
SALT_ATTEMPTS = 3
SALT_WAIT_SECONDS = 1.5


class _BoxSession:
    def __init__(self, connection: OfbBleConnection):
        self.connection = connection
        self.queue: asyncio.Queue[HuaweiSppPackage] = asyncio.Queue()

    def push(self, package: HuaweiSppPackage):
        self.queue.put_nowait(package)

    async def send(self, package: HuaweiSppPackage):
        await self.connection.write(package.to_bytes())

    async def wait(self, command_id: bytes, timeout: float) -> HuaweiSppPackage | None:
        try:
            async with asyncio.timeout(timeout):
                while True:
                    package = await self.queue.get()
                    if package.command_id == command_id:
                        return package
        except TimeoutError:
            return None


class OfbHuaweiFindBoxHandler(OfbDriverHandlerHuawei):
    """Find the charging case: BLE discovery, 0x2BB4 challenge, 0x2B5D/0x2B5E side=3."""

    handler_id = "find_box"
    commands = [CMD_FIND_AUTH, CMD_FIND_EARBUD_SET, CMD_FIND_EARBUD_STATE, INFO_COMMAND]
    init_timeout = 7
    init_attempt_max = 1

    properties = [
        ("config", "find_box_available"),
        ("config", "find_box_supported"),
        ("config", "find_box"),
        ("state", "find_box_ringing"),
        ("state", "box_present"),
        ("state", "box_battery_level"),
        ("state", "box_battery_max"),
        ("state", "box_left_in_box"),
        ("state", "box_right_in_box"),
        ("state", "box_mac"),
    ]

    def __init__(self, transport: OfbBleTransport | None = None):
        self._transport = transport or BleakBleTransport(
            BOX_SERVICE_UUID, BOX_TX_UUID, BOX_RX_UUID, BOX_ADV_SERVICE_UUID)
        self._salt: bytes | None = None
        self._supported = False
        self._box_address: str | None = None
        self._forward_box_mac: str | None = None
        self._box_present = False
        self._box_misses = 0
        self._box_state: int | None = None
        self._ringing = False
        self._session: _BoxSession | None = None
        self._ble_lock = asyncio.Lock()
        self._stop_task: asyncio.Task | None = None
        self._scan_task: asyncio.Task | None = None

    # ---- lifecycle ---------------------------------------------------

    async def on_init(self):
        await self.driver.put_property("config", "find_box_available", "true")
        await self.driver.put_property("config", "find_box_supported", "false")
        await self.driver.put_property("state", "find_box_ringing", "false")
        await self.driver.put_property("state", "box_present", "false")
        await self._read_box_mac()
        if await self._ensure_salt():
            self._supported = True
            await self.driver.put_property("config", "find_box_supported", "true")
            self._scan_task = asyncio.create_task(self._scan_loop())

    async def _read_box_mac(self) -> str | None:
        """Read the paired case MAC from the device-info handler (param 27, bytes reversed)."""
        mac = None
        info = await self.driver.get_property("info", None, {}) or {}
        raw = info.get("field_27", "") if isinstance(info, dict) else ""
        if raw:
            try:
                mac = decode_mac(bytes.fromhex(raw))
            except ValueError:
                log.warning(f"Device info field_27 is not a hex MAC: {raw}")
        if mac is None:
            # The info handler normally fetches all params; this fallback covers models that skip 27.
            try:
                response = await self.driver.send_package(
                    HuaweiSppPackage.read_rq(INFO_COMMAND, [INFO_PARAM_BOX_MAC]), 2)
            except Exception:
                log.exception("Reading charging-case MAC from device info failed")
                response = None
            mac = parse_box_mac_info(response)
        if mac is None:
            log.info("Device info has no charging-case MAC; falling back to a BLE scan")
            return None
        self._forward_box_mac = mac
        self._box_address = mac
        await self.driver.put_property("state", "box_mac", mac)
        log.info(f"Charging case MAC from earbuds: {mac}")
        return mac

    async def _ensure_salt(self) -> bool:
        if self._salt is not None:
            return True
        for attempt in range(SALT_ATTEMPTS):
            try:
                response = await self.driver.send_package(build_salt_rq(), SALT_WAIT_SECONDS)
            except Exception:
                log.exception("Fetching charging-case salt failed")
                continue
            if response is None:
                continue
            if response.find_param(1) != b"1":
                # 0x2BB4 is shared with box-tone feature queries; a late 0x10 reply can land here.
                log.info("Ignoring unrelated 0x2BB4 reply while fetching charging-case salt")
                continue
            salt = response.find_param(5)
            if len(salt) == 16:
                self._salt = salt
                return True
            log.info(f"Charging-case salt has unexpected length {len(salt)} "
                     f"(attempt {attempt + 1}/{SALT_ATTEMPTS})")
        log.info("Charging-case salt is unavailable; find-box disabled")
        return False

    # ---- BLE discovery -----------------------------------------------

    async def _scan_for_box(self, timeout: float) -> BoxAdvertisement | None:
        advertisements = await self._transport.scan(timeout)
        target = normalize_mac(self.driver.device_address)
        for advertisement in advertisements:
            payload = advertisement.service_data.get(BOX_ADV_SERVICE_UUID)
            if payload is None:
                continue
            box = parse_box_adv(payload, advertisement.address)
            if box is None or normalize_mac(box.earbud_mac) != target:
                continue
            return box
        return None

    async def _apply_advertisement(self, box: BoxAdvertisement):
        if self._box_address != box.address:
            log.info(f"Charging case found: {box.address}")
        if self._forward_box_mac and normalize_mac(box.address) != normalize_mac(self._forward_box_mac):
            log.warning(f"Case address {box.address} differs from device info {self._forward_box_mac}")
        self._box_address = box.address
        self._box_present = True
        self._box_misses = 0
        await self.driver.put_property("state", "box_present", "true")
        if not self._forward_box_mac:
            await self.driver.put_property("state", "box_mac", box.address)
        await self.driver.put_property("state", "box_battery_level", str(box.battery_level))
        await self.driver.put_property("state", "box_battery_max", str(BOX_BATTERY_MAX))
        await self.driver.put_property("state", "box_left_in_box",
                                       "true" if box.left_in_box else "false")
        await self.driver.put_property("state", "box_right_in_box",
                                       "true" if box.right_in_box else "false")

    async def _mark_box_absent(self):
        self._box_present = False
        await self.driver.put_property("state", "box_present", "false")
        await self.driver.put_property("state", "box_battery_level", "")
        await self.driver.put_property("state", "box_left_in_box", "")
        await self.driver.put_property("state", "box_right_in_box", "")

    async def _scan_loop(self):
        """Keep the broadcast battery fresh. Scanning pauses while the case is connected."""
        while self.driver.started:
            try:
                if not self._ble_lock.locked() and not self._ringing:
                    box = await self._scan_for_box(SCAN_WINDOW_SECONDS)
                    if box is not None:
                        await self._apply_advertisement(box)
                    elif self._box_present:
                        self._box_misses += 1
                        if self._box_misses >= STALE_AFTER_MISSES:
                            await self._mark_box_absent()
            except asyncio.CancelledError:
                return
            except Exception:
                log.exception("Charging-case advertisement scan failed")

            for _ in range(int(SCAN_INTERVAL_SECONDS)):
                if not self.driver.started:
                    return
                await asyncio.sleep(1)

    # ---- ringing -----------------------------------------------------

    def _on_ble_data(self, data: bytes):
        try:
            package = HuaweiSppPackage.from_bytes(data)
        except Exception:
            log.debug(f"Ignoring malformed charging-case frame: {data.hex(' ')}")
            return

        if self._session is not None:
            self._session.push(package)

        state = parse_box_state(package)
        if state is not None:
            asyncio.create_task(self._apply_box_state(state))

    async def _apply_box_state(self, state: int):
        previous = self._box_state
        self._box_state = state
        ringing = state == FIND_EARBUD_STATE_RING
        if ringing != self._ringing:
            self._ringing = ringing
            await self.driver.put_property("state", "find_box_ringing",
                                           "true" if ringing else "false")

        # The case stopped on its own (button or timeout): release the BLE link
        if not ringing and previous == FIND_EARBUD_STATE_RING and self._session is not None:
            self._cancel_auto_stop()
            asyncio.create_task(self._close_session())

    def _schedule_auto_stop(self):
        self._cancel_auto_stop()

        async def guard():
            try:
                await asyncio.sleep(MAX_RING_SECONDS)
                log.info("Charging-case ring timeout, stopping")
                await self._stop_ring()
            except asyncio.CancelledError:
                pass
            except Exception:
                log.exception("Auto-stop of the charging-case ring failed")

        self._stop_task = asyncio.create_task(guard())

    def _cancel_auto_stop(self):
        if self._stop_task is not None and not self._stop_task.done():
            self._stop_task.cancel()
        self._stop_task = None

    async def _close_session(self):
        session, self._session = self._session, None
        if session is not None:
            try:
                await session.connection.close()
            except Exception:
                log.exception("Closing charging-case BLE session failed")

    async def _authenticate(self, session: _BoxSession) -> bool:
        if self._salt is None:
            return False
        for attempt in range(AUTH_ATTEMPTS):
            rand = os.urandom(16)
            try:
                await session.send(build_auth_rq(rand, self._salt))
            except Exception:
                log.exception("Writing charging-case auth frame failed")
                return False
            response = await session.wait(CMD_FIND_AUTH, AUTH_WAIT_SECONDS)
            if auth_succeeded(response):
                return True
            log.info(f"Charging-case auth attempt {attempt + 1} failed")
        return False

    async def _connect_and_auth(self) -> _BoxSession | None:
        if self._salt is None and not await self._ensure_salt():
            return None

        address = self._box_address
        if address is None:
            box = await self._scan_for_box(CONNECT_SCAN_SECONDS)
            if box is None:
                log.info("Charging case not found in BLE scan")
                self._box_present = False
                await self._mark_box_absent()
                return None
            address = box.address
            await self._apply_advertisement(box)

        connection = await self._open_connection(address)
        if connection is None:
            # The address from device info may be stale or the case may be advertising under a new one.
            box = await self._scan_for_box(CONNECT_SCAN_SECONDS)
            if box is None:
                log.info("Charging case connect failed and is not advertising")
                return None
            if normalize_mac(box.address) != normalize_mac(address):
                log.info(f"Retrying charging case at advertisement address {box.address}")
            address = box.address
            await self._apply_advertisement(box)
            connection = await self._open_connection(address)
            if connection is None:
                return None

        session = _BoxSession(connection)
        self._session = session
        if not await self._authenticate(session):
            await self._close_session()
            return None

        if not self._box_present:
            self._box_present = True
            await self.driver.put_property("state", "box_present", "true")
        return session

    async def _open_connection(self, address: str) -> OfbBleConnection | None:
        try:
            return await self._transport.open(address, self._on_ble_data)
        except Exception:
            log.exception(f"Connecting to charging case {address} failed")
            return None

    async def _ring(self) -> bool:
        async with self._ble_lock:
            if self._ringing:
                return True
            if not self._supported:
                log.info("Charging-case ring is not supported by this device")
                return False

            session = await self._connect_and_auth()
            if session is None:
                return False

            try:
                await session.send(build_box_state_rq())
                await session.wait(CMD_FIND_EARBUD_STATE, 1.0)
                await session.send(build_box_ring_rq(FIND_EARBUD_STATE_RING))
                await asyncio.sleep(0.5)
            except Exception:
                log.exception("Starting the charging-case ring failed")
                await self._close_session()
                return False

            self._ringing = True
            self._box_state = FIND_EARBUD_STATE_RING
            await self.driver.put_property("state", "find_box_ringing", "true")
            self._schedule_auto_stop()
            return True

    async def _stop_ring(self):
        async with self._ble_lock:
            self._cancel_auto_stop()
            session = self._session
            if session is not None:
                try:
                    await session.send(build_box_ring_rq(FIND_EARBUD_STATE_STOP))
                    await asyncio.sleep(0.3)
                except Exception:
                    log.exception("Stopping the charging-case ring failed")
                finally:
                    await self._close_session()

            self._ringing = False
            self._box_state = FIND_EARBUD_STATE_STOP
            await self.driver.put_property("state", "find_box_ringing", "false")

    async def set_property(self, group: str, prop: str, value: str):
        if group != "config" or prop != "find_box":
            return False

        action = (value or "").strip().lower()
        if action == "ring":
            return await self._ring()
        if action == "stop":
            await self._stop_ring()
            return True
        log.warning(f"Unknown find_box action: {value}")
        return False
