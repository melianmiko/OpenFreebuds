import asyncio
import socket

from openfreebuds_backend.dummy import SppTransport


class _BluetoothSocketTransport:
    """SPP transport backed by Python's stdlib AF_BLUETOOTH socket (Linux, Windows)."""

    async def open(self, address, channel, *, connect_delay=0):
        sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        sock.settimeout(2)
        if connect_delay:
            await asyncio.sleep(connect_delay)
        sock.connect((address, channel))
        return await asyncio.open_connection(sock=sock)


def get_default_transport() -> SppTransport:
    return _BluetoothSocketTransport()
