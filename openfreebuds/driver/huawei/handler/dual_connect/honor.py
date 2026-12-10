import asyncio
import json

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.driver.huawei.utils import read_variable_tlvs
from openfreebuds.exceptions import FbNotReadyError, OfbDriverError


class OfbHonorDualConnectHandler(OfbDriverHandlerHuawei):
    handler_id = "dual_connect"
    properties = [
        ("dual_connect", "enabled"),
        ("dual_connect", "refresh"),
        ("dual_connect", "disconnect"),
    ]

    # HONOR reverses the switch read/write IDs used by the Huawei handler.
    _READ_SWITCH = b"\x2b\x2e"
    _WRITE_SWITCH = b"\x2b\x2f"
    _READ_DEVICES = b"\x2b\x33"
    _DISCONNECT_DEVICE = b"\x2b\x34"
    _READ_CURRENT_DEVICE = b"\x2b\x39"

    def __init__(self):
        self._lock = asyncio.Lock()

    async def on_init(self):
        async with self._lock:
            await self._refresh()

    async def set_property(self, group: str, prop: str, value: str):
        async with self._lock:
            if prop == "enabled":
                if value not in ("true", "false"):
                    raise ValueError("Multipoint requires true or false")
                desired = int(value == "true")
                try:
                    await self.driver.send_package(
                        HuaweiSppPackage.change_rq(self._WRITE_SWITCH, [(1, desired)]), timeout=2
                    )
                except TimeoutError:
                    # The earbuds may have applied the setting without acknowledging it.
                    pass
                if await self._refresh() != desired:
                    raise OfbDriverError("The earbuds did not apply the multipoint setting")
            elif prop == "disconnect":
                await self._disconnect(value)
            else:
                await self._refresh(report_device_error=True)

    async def _disconnect(self, identifier: str):
        devices = await self._read_devices()
        device = devices.get(identifier)
        if device is None:
            raise OfbDriverError("The earbuds no longer list that paired device")
        if not device["connected"]:
            await self._put_devices(devices)
            return

        target = bytes.fromhex(identifier)
        reply = await self.driver.send_package(HuaweiSppPackage.read_rq(self._READ_CURRENT_DEVICE, [1]), timeout=2)
        current = reply.find_param(1)
        if not current:
            raise OfbDriverError("The earbuds did not identify the current host")

        # Disconnecting the current host closes the control socket before it can reply.
        await self.driver.send_package(HuaweiSppPackage.change_rq_nowait(self._DISCONNECT_DEVICE, [(1, target), (2, 0)]))
        for _ in range(5):
            await asyncio.sleep(0.4)
            if target == current and not await self.driver.is_device_online():
                return
            try:
                devices = await self._read_devices()
            except (OSError, FbNotReadyError):
                continue
            if identifier in devices and not devices[identifier]["connected"]:
                await self._put_devices(devices)
                return
        raise OfbDriverError("The earbuds did not confirm that the device disconnected")

    async def _refresh(self, *, report_device_error: bool = False) -> int:
        reply = await self.driver.send_package(HuaweiSppPackage.read_rq(self._READ_SWITCH, [1]))
        state = reply.find_param(1)
        if state not in (b"\x00", b"\x01"):
            raise OfbDriverError("The earbuds did not report their multipoint setting")

        list_error = None
        try:
            devices = await self._read_devices()
        except (TimeoutError, ValueError) as error:
            devices = {}
            list_error = error
        await self.driver.put_property("dual_connect", None, {
            "enabled": json.dumps(bool(state[0])),
            "manage_devices": "false",
            "disconnect_devices": "true",
            "devices": json.dumps(devices),
        }, extend_group=True)
        if report_device_error and list_error is not None:
            raise OfbDriverError("The earbuds did not report their paired devices") from list_error
        return state[0]

    async def _put_devices(self, devices: dict):
        await self.driver.put_property("dual_connect", "devices", json.dumps(devices))

    async def _read_devices(self) -> dict:
        reply = await self.driver.send_package(
            HuaweiSppPackage.read_rq(self._READ_DEVICES, [1]), timeout=1
        )

        devices = {}
        for tag, record in read_variable_tlvs(reply.find_param(1)):
            if tag != 2:
                continue
            fields = dict(read_variable_tlvs(record))
            name = fields.get(3, b"").decode("utf-8", "replace")
            identifier = fields.get(5)
            if identifier and name:
                devices[identifier.hex()] = {
                    "name": name,
                    "connected": fields.get(6) == b"\x01",
                    "auto_connect": None,
                    "preferred": False,
                    "playing": fields.get(8) == b"\x01",
                }
        return devices
