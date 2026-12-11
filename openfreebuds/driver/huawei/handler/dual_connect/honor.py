import asyncio
import json
from contextlib import suppress

import openfreebuds_backend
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
        ("dual_connect", "unpair"),
        ("dual_connect", "unpair_current"),
    ]

    # HONOR reverses the switch read/write IDs used by the Huawei handler.
    _READ_SWITCH = b"\x2b\x2e"
    _WRITE_SWITCH = b"\x2b\x2f"
    _READ_DEVICES = b"\x2b\x33"
    _CHANGE_DEVICE = b"\x2b\x34"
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
            elif prop in ("disconnect", "unpair"):
                await self._change_device(value, unpair=prop == "unpair")
            elif prop == "unpair_current":
                return await self._unpair_current_host(value)
            else:
                await self._refresh(report_device_error=True)

    async def _change_device(self, identifier: str, *, unpair: bool):
        try:
            devices = await self._read_devices()
        except ValueError as error:
            raise OfbDriverError("The earbuds did not report their paired devices") from error
        device = devices.get(identifier)
        if device is None:
            raise OfbDriverError("The earbuds no longer list that paired device")
        if not unpair and not device["connected"]:
            await self._put_devices(devices)
            return

        current = await self._read_current_host()
        if not current or (unpair and not devices.get(current, {}).get("connected")):
            raise OfbDriverError("The earbuds did not identify the current host")
        if unpair and current == identifier:
            raise OfbDriverError("The selected device is now the current host")

        # Disconnecting the current host closes the control socket before it can reply.
        action = 2 if unpair else 0
        await self.driver.send_package(HuaweiSppPackage.change_rq_nowait(self._CHANGE_DEVICE, [
            (1, bytes.fromhex(identifier)), (2, action),
        ]))
        for _ in range(5):
            await asyncio.sleep(0.4)
            if identifier == current and not await self.driver.is_device_online():
                return
            try:
                devices = await self._read_devices()
            except (OSError, FbNotReadyError, ValueError):
                continue
            if unpair:
                # Require the current host to remain connected in the readback.
                confirmed = devices.get(current, {}).get("connected") and identifier not in devices
            else:
                confirmed = identifier in devices and not devices[identifier]["connected"]
            if confirmed:
                await self._put_devices(devices)
                return
        if unpair:
            raise OfbDriverError("The earbuds did not confirm that the device was unpaired")
        raise OfbDriverError("The earbuds did not confirm that the device disconnected")

    async def _unpair_current_host(self, identifier: str) -> dict[str, bool]:
        unpair = getattr(openfreebuds_backend, "bt_unpair", None)
        if unpair is None:
            raise OfbDriverError("This platform does not support removing the local Bluetooth pairing")
        if not identifier or await self._read_current_host() != identifier:
            raise OfbDriverError("The earbuds did not identify the selected device as the current host")
        adapter_address = self.driver.get_local_bluetooth_address()
        if not adapter_address:
            raise OfbDriverError("Could not identify this computer's Bluetooth adapter")

        command = HuaweiSppPackage.change_rq(self._CHANGE_DEVICE, [(1, bytes.fromhex(identifier)), (2, 2)])
        try:
            reply = await self.driver.send_package(command, timeout=2)
            status = reply.find_param(127)
        except TimeoutError:
            status = b""
        confirmed = status == b"\x00\x01\x86\xa0"
        if status and not confirmed:
            raise OfbDriverError("The earbuds rejected the unpair request")
        # Self-unpair can close RFCOMM before an acknowledgment arrives.
        if not confirmed and self.driver.healthy():
            raise OfbDriverError("The earbuds did not confirm the unpair request")

        return {
            "earbuds_confirmed": confirmed,
            "local_pairing_removed": await unpair(self.driver.device_address, adapter_address),
        }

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
        current = ""
        if devices:
            with suppress(TimeoutError):
                current = await self._read_current_host(timeout=1)
        await self.driver.put_property("dual_connect", None, {
            "enabled": json.dumps(bool(state[0])),
            "manage_devices": "false",
            "disconnect_devices": "true",
            "unpair_devices": "true",
            "unpair_current_host": json.dumps(hasattr(openfreebuds_backend, "bt_unpair")),
            "current_host": current if current in devices else "",
            "devices": json.dumps(devices),
        }, extend_group=True)
        if report_device_error and list_error is not None:
            raise OfbDriverError("The earbuds did not report their paired devices") from list_error
        return state[0]

    async def _put_devices(self, devices: dict):
        await self.driver.put_property("dual_connect", "devices", json.dumps(devices))

    async def _read_current_host(self, timeout: int = 2) -> str:
        reply = await self.driver.send_package(HuaweiSppPackage.read_rq(self._READ_CURRENT_DEVICE, [1]), timeout=timeout)
        return reply.find_param(1).hex()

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
