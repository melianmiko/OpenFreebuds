import asyncio
import logging
from contextlib import suppress
from typing import Optional

from dbus_next import BusType
from dbus_next.errors import DBusError, InterfaceNotFoundError
from dbus_next.aio import MessageBus, ProxyObject
from dbus_next.introspection import Node

log = logging.getLogger("OfbLinuxBackend")


class DBusConn:
    system: MessageBus = None
    bluez: ProxyObject = None
    bluez_introspect: Node = None

    @staticmethod
    async def prepare():
        if DBusConn.system is None:
            DBusConn.system = await MessageBus(bus_type=BusType.SYSTEM).connect()
        if DBusConn.bluez_introspect is None or DBusConn.bluez is None:
            DBusConn.bluez_introspect = await DBusConn.system.introspect("org.bluez", "/")
            DBusConn.bluez = DBusConn.system.get_proxy_object("org.bluez", "/",
                                                              DBusConn.bluez_introspect)


# noinspection PyUnresolvedReferences
async def bt_is_connected(address):
    with suppress(AttributeError, DBusError, InterfaceNotFoundError):
        device, device_introspect = await _dbus_find_bt_device(address)
        if device is None:
            return None

        interface = device.get_interface("org.bluez.Device1")
        return await interface.get_connected()

    return False


async def bt_connect(address):
    try:
        device, device_introspect = await _dbus_find_bt_device(address)
        if device is None:
            return None

        interface = device.get_interface("org.bluez.Device1")
        # noinspection PyUnresolvedReferences
        await interface.call_connect()
        await asyncio.sleep(1)
        return True
    except DBusError:
        log.exception(f"Failed to change connection state of {address}")
        return False


async def bt_disconnect(address):
    try:
        device, device_introspect = await _dbus_find_bt_device(address)
        if device is None:
            return None

        interface = device.get_interface("org.bluez.Device1")
        # noinspection PyUnresolvedReferences
        await interface.call_disconnect()
        await asyncio.sleep(1)
        return True
    except DBusError:
        log.exception(f"Failed to change connection state of {address}")
        return False


async def bt_unpair(address: str, adapter_address: str) -> bool:
    address = address.upper()
    adapter_address = adapter_address.upper()
    try:
        await DBusConn.prepare()
        objects = await DBusConn.bluez.get_interface("org.freedesktop.DBus.ObjectManager").call_get_managed_objects()
        adapter_path = next((path for path, interfaces in objects.items()
                             if (adapter := interfaces.get("org.bluez.Adapter1"))
                             and adapter["Address"].value == adapter_address), None)
        if adapter_path is None:
            return False

        for path, interfaces in objects.items():
            device = interfaces.get("org.bluez.Device1")
            if device and device["Address"].value == address and device["Adapter"].value == adapter_path:
                node = await DBusConn.system.introspect("org.bluez", adapter_path)
                adapter_proxy = DBusConn.system.get_proxy_object("org.bluez", adapter_path, node)
                await adapter_proxy.get_interface("org.bluez.Adapter1").call_remove_device(path)
                break
        return True
    except (OSError, DBusError, InterfaceNotFoundError):
        log.exception("Failed to remove the pairing for %s on %s", address, adapter_address)
        return False


async def bt_list_devices():
    scan_results = []

    with suppress(DBusError):
        await DBusConn.prepare()
        if DBusConn.bluez is None:
            return scan_results
        obj_manager = DBusConn.bluez.get_interface("org.freedesktop.DBus.ObjectManager")
        # noinspection PyUnresolvedReferences
        all_objects = await obj_manager.call_get_managed_objects()

        for path in all_objects:
            if "org.bluez.Device1" in all_objects[path]:
                device_introspect = await DBusConn.system.introspect("org.bluez", path)
                device = DBusConn.system.get_proxy_object("org.bluez", path, device_introspect)
                properties = device.get_interface("org.freedesktop.DBus.Properties")
                # noinspection PyUnresolvedReferences
                props = await properties.call_get_all("org.bluez.Device1")

                try:
                    scan_results.append({
                        "name": props.get("Name").value,
                        "address": props.get("Address").value,
                        "connected": props.get("Connected").value
                    })
                except AttributeError:
                    log.debug(f"Skip broken bluez device {path}")

    return scan_results


async def _dbus_find_bt_device(address: str) -> tuple[Optional[ProxyObject], Optional[Node]]:
    with suppress(DBusError):
        await DBusConn.prepare()
        if DBusConn.bluez is None:
            return None, None
        obj_manager = DBusConn.bluez.get_interface("org.freedesktop.DBus.ObjectManager")
        # noinspection PyUnresolvedReferences
        all_objects = await obj_manager.call_get_managed_objects()

        for path, interfaces in all_objects.items():
            addr = interfaces.get("org.bluez.Device1", {}).get("Address")
            if addr is not None and addr.value == address:
                device_introspect = await DBusConn.system.introspect("org.bluez", path)
                device = DBusConn.system.get_proxy_object("org.bluez", path, device_introspect)
                return device, device_introspect

    return None, None


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    asyncio.run(bt_is_connected("20:18:5B:04:CB:74"))
