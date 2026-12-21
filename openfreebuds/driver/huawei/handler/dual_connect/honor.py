import asyncio
import json
from contextlib import suppress

from openfreebuds.driver.huawei.driver.generic import OfbDriverHandlerHuawei
from openfreebuds.driver.huawei.package import HuaweiSppPackage, read_variable_tlvs
from openfreebuds.exceptions import OfbDriverError


class OfbHonorDualConnectHandler(OfbDriverHandlerHuawei):
    """The X10 Pro uses opaque host IDs and reverses Huawei's switch commands."""

    handler_id = "dual_connect"
    properties = [("dual_connect", "")]
    init_attempt_max = 1
    READ_SWITCH = b"\x2b\x2e"
    WRITE_SWITCH = b"\x2b\x2f"
    READ_DEVICES = b"\x2b\x33"
    CHANGE_DEVICE = b"\x2b\x34"
    READ_HOST = b"\x2b\x39"
    ignore_commands = [CHANGE_DEVICE]

    def __init__(self):
        self._lock = asyncio.Lock()

    async def _read(self, command: bytes) -> bytes:
        reply = await self.driver.send_package(HuaweiSppPackage.read_rq(command, [1]), timeout=1)
        return reply.find_param(1)

    async def on_init(self):
        async with self._lock:
            await self._refresh()

    async def _refresh(self):
        state = await self._read(self.READ_SWITCH)
        if state not in (b"\x00", b"\x01"):
            raise OfbDriverError("Missing multipoint setting")
        enabled = json.dumps(bool(state[0]))
        devices, _ = await self._read_devices()
        await self.driver.put_property("dual_connect", None, {
            "enabled": enabled, "devices": json.dumps(devices),
        })
        return enabled

    async def _read_devices(self):
        devices = {}
        current = ""
        try:
            for tag, record in read_variable_tlvs(await self._read(self.READ_DEVICES)):
                if tag != 2:
                    continue
                fields = dict(read_variable_tlvs(record))
                identifier = fields.get(5, b"").hex()
                if not identifier or not fields.get(3) or fields.get(6) not in (b"\x00", b"\x01"):
                    raise ValueError("Invalid paired device")
                devices[identifier] = {
                    "mac": None,
                    "name": fields[3].decode("utf-8", "replace"),
                    "connected": fields[6] == b"\x01",
                    "playing": fields.get(8) == b"\x01",
                }
        except (TimeoutError, ValueError):
            devices.clear()
        if devices:
            with suppress(TimeoutError):
                current = (await self._read(self.READ_HOST)).hex()
        # Without a known, connected host the list is read-only.
        known = devices.get(current, {}).get("connected", False)
        for identifier, row in devices.items():
            row["can_unpair"] = known and identifier != current
            row["can_toggle"] = row["can_unpair"] and row["connected"]
        return devices, current

    async def set_property(self, group: str, prop: str, value: str):
        async with self._lock:
            if prop == "refresh":
                await self._refresh()
            elif prop == "enabled" and value in ("true", "false"):
                with suppress(TimeoutError):
                    request = HuaweiSppPackage.change_rq(self.WRITE_SWITCH, [(1, int(value == "true"))])
                    await self.driver.send_package(request, timeout=2)
                if await self._refresh() != value:
                    raise OfbDriverError("The earbuds did not apply the multipoint setting")
            else:
                identifier, _, field = prop.partition(":")
                if (field, value) not in (("connected", "false"), ("name", "")):
                    raise ValueError("Unsupported dual-connect action")
                await self._change_device(identifier, unpair=field == "name")

    async def _change_device(self, identifier: str, unpair: bool):
        # Recheck the target and the host after the user confirms the action.
        devices, current = await self._read_devices()
        if not devices.get(identifier, {}).get("can_unpair" if unpair else "can_toggle"):
            await self.driver.put_property("dual_connect", "devices", json.dumps(devices))
            raise OfbDriverError("The selected device is no longer an available peer")
        await self.driver.send_package(HuaweiSppPackage.change_rq_nowait(self.CHANGE_DEVICE, [
            (1, bytes.fromhex(identifier)), (2, 2 if unpair else 0),
        ]))
        # The command may not be acknowledged. An empty list never confirms removal.
        confirmed = False
        for _ in range(5):
            await asyncio.sleep(0.4)
            devices, host = await self._read_devices()
            if host != current or not devices.get(current, {}).get("connected"):
                continue
            disconnected = devices.get(identifier, {}).get("connected") is False
            confirmed = identifier not in devices if unpair else disconnected
            if confirmed:
                break
        await self.driver.put_property("dual_connect", "devices", json.dumps(devices))
        if not confirmed:
            raise OfbDriverError("The earbuds did not confirm the device change")
