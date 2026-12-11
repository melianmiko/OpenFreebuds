import asyncio
import sys
from importlib.util import find_spec, module_from_spec
from types import ModuleType
from unittest.mock import AsyncMock

import pytest

from openfreebuds.driver.huawei.driver.generic import OfbDriverHuaweiGeneric


def _macos_reader(monkeypatch):
    # Load the actual reader and bridge without importing the native frameworks.
    spec = find_spec("openfreebuds_backend.darwin.rfcomm_transport")
    transport = module_from_spec(spec)
    foundation = ModuleType("Foundation")
    foundation.NSObject = object
    foundation.NSDate = foundation.NSRunLoop = foundation.NSDefaultRunLoopMode = None
    with monkeypatch.context() as imports:
        imports.setitem(sys.modules, "Foundation", foundation)
        imports.setitem(sys.modules, "IOBluetooth", ModuleType("IOBluetooth"))
        imports.setitem(sys.modules, "objc", ModuleType("objc"))
        spec.loader.exec_module(transport)

    bridge = transport._Bridge(asyncio.get_running_loop())
    bridge._on_open_complete(0)
    return transport._RFCOMMReader(bridge), bridge._on_data, bridge._on_closed


@pytest.mark.asyncio
@pytest.mark.parametrize("transport", ["asyncio", "macos"])
async def test_huawei_receiver_keeps_back_to_back_frames_and_their_full_crc(transport, monkeypatch):
    if transport == "macos":
        reader, feed_data, feed_eof = _macos_reader(monkeypatch)
    else:
        reader = asyncio.StreamReader()
        feed_data, feed_eof = reader.feed_data, reader.feed_eof

    driver = OfbDriverHuaweiGeneric("")
    driver._handle_raw_pkg = AsyncMock()
    reply = bytes.fromhex("5a00090001397f04000186a0ddb3")
    notification = bytes.fromhex("5a0009002b8b0101010201005b59")
    empty_reply = bytes.fromhex("5a0003002b33b166")

    receiver = asyncio.create_task(driver._loop_recv(reader))
    feed_data(reply[:2])
    await asyncio.sleep(0)
    feed_data(reply[2:-1])
    await asyncio.sleep(0)
    assert driver._handle_raw_pkg.await_count == 0

    feed_data(reply[-1:] + notification + empty_reply + reply[:-1])
    feed_eof()
    await asyncio.wait_for(receiver, timeout=1)
    assert [call.args[0] for call in driver._handle_raw_pkg.await_args_list] == [reply, notification, empty_reply]
