"""Minimal BLE transport abstraction used by the charging-case find handler.

Only bleak is used as a backend: Windows goes through WinRT, Linux through BlueZ
and macOS through CoreBluetooth. SPP keeps using the native transport, because
WinRT RFCOMM sockets collide with the SPP port (WSAEADDRINUSE 10048).
"""
import asyncio
from typing import Callable, Protocol


class OfbBleAdvertisement:
    def __init__(self, address: str, name: str | None, service_data: dict[str, bytes]):
        self.address = address
        self.name = name
        self.service_data = service_data


class OfbBleConnection(Protocol):
    async def write(self, data: bytes):
        ...

    async def close(self):
        ...


class OfbBleTransport(Protocol):
    async def scan(self, timeout: float) -> list[OfbBleAdvertisement]:
        ...

    async def open(self, address: str, on_data: Callable[[bytes], None]) -> OfbBleConnection:
        ...


class BleakBleConnection:
    def __init__(self, client, tx_uuid: str, rx_uuid: str):
        self._client = client
        self._tx_uuid = tx_uuid
        self._rx_uuid = rx_uuid

    @property
    def is_connected(self) -> bool:
        return bool(self._client.is_connected)

    async def write(self, data: bytes):
        await self._client.write_gatt_char(self._tx_uuid, data, response=True)

    async def close(self):
        try:
            await self._client.stop_notify(self._rx_uuid)
        except Exception:
            pass
        try:
            await self._client.disconnect()
        except Exception:
            pass


class BleakBleTransport:
    """bleak-backed transport for one GATT service (the HUAWEI charging case)."""

    CONNECT_TIMEOUT = 20.0

    def __init__(self, service_uuid: str, tx_uuid: str, rx_uuid: str,
                 advert_service_uuid: str | None = None):
        # GATT service and advertised service-data UUID are usually different:
        # HUAWEI cases expose a vendor GATT service but advertise under 0xFDEE.
        self._service_uuid = service_uuid.lower()
        self._advert_service_uuid = (advert_service_uuid or service_uuid).lower()
        self._tx_uuid = tx_uuid
        self._rx_uuid = rx_uuid

    async def scan(self, timeout: float) -> list[OfbBleAdvertisement]:
        from bleak import BleakScanner

        found: dict[str, OfbBleAdvertisement] = {}

        def on_detection(device, advertisement):
            service_data = {
                str(uuid).lower(): bytes(value)
                for uuid, value in advertisement.service_data.items()
            }
            if self._advert_service_uuid not in service_data:
                return
            found[device.address.upper()] = OfbBleAdvertisement(
                address=device.address.upper(),
                name=advertisement.local_name or device.name,
                service_data=service_data,
            )

        async with BleakScanner(detection_callback=on_detection):
            await asyncio.sleep(timeout)

        return list(found.values())

    async def open(self, address: str, on_data: Callable[[bytes], None]) -> OfbBleConnection:
        from bleak import BleakClient

        client = BleakClient(address, timeout=self.CONNECT_TIMEOUT)
        await client.connect()
        try:
            await client.start_notify(self._rx_uuid, lambda _char, data: on_data(bytes(data)))
        except Exception:
            try:
                await client.disconnect()
            except Exception:
                pass
            raise

        return BleakBleConnection(client, self._tx_uuid, self._rx_uuid)
