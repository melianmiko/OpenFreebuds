import asyncio
from unittest.mock import AsyncMock

import pytest

from openfreebuds.driver.huawei.driver.generic import OfbDriverHuaweiGeneric


@pytest.mark.asyncio
async def test_receive_fragmented_and_consecutive_frames():
    reader = asyncio.StreamReader()
    driver = OfbDriverHuaweiGeneric("")
    driver._handle_raw_pkg = AsyncMock()
    reply = bytes.fromhex("5a00090001397f04000186a0ddb3")
    notification = bytes.fromhex("5a0009002b8b0101010201005b59")
    empty_reply = bytes.fromhex("5a0003002b33b166")

    receiver = asyncio.create_task(driver._loop_recv(reader))
    reader.feed_data(reply[:2])
    await asyncio.sleep(0)
    reader.feed_data(reply[2:-1])
    await asyncio.sleep(0)
    assert driver._handle_raw_pkg.await_count == 0

    reader.feed_data(reply[-1:] + notification + empty_reply + reply[:-1])
    reader.feed_eof()
    await asyncio.wait_for(receiver, timeout=1)
    assert [call.args[0] for call in driver._handle_raw_pkg.await_args_list] == [reply, notification, empty_reply]
