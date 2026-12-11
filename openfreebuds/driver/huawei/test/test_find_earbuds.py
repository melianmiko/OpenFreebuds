from unittest.mock import AsyncMock

import pytest

from openfreebuds.driver.generic import OfbDriverGeneric
from openfreebuds.driver.huawei.driver.debug import FbDriverHuaweiGenericFixture
from openfreebuds.driver.huawei.handler.find_earbuds import OfbHonorFindEarbudsHandler
from openfreebuds.driver.huawei.package import HuaweiSppPackage
from openfreebuds.exceptions import OfbDriverError


def mock_responses(handler, responses):
    responses = iter(responses)

    async def send(request, **kwargs):
        response = next(responses)
        if response is TimeoutError:
            raise TimeoutError
        if request.command_id == b"\x2b\x76":
            await handler.on_package(response)
            return None
        return response

    handler.driver.send_package = AsyncMock(side_effect=send)


@pytest.mark.asyncio
@pytest.mark.parametrize("connection_state", [b"\x00", b""])
async def test_honor_ring_requires_confirmed_connection(connection_state):
    handler = OfbHonorFindEarbudsHandler()
    handler.driver = AsyncMock()
    handler.driver.send_package.return_value = HuaweiSppPackage(b"\x2b\x74", [(1, connection_state), (2, 1)])

    with pytest.raises(OfbDriverError, match="The selected earbud is not connected"):
        await handler.set_property("find_earbuds", "left", "true")

    assert [call.args[0].command_id for call in handler.driver.send_package.await_args_list] == [b"\x2b\x74"]


@pytest.mark.asyncio
@pytest.mark.parametrize("wear_state", [b"\x01", b""])
async def test_honor_ring_requires_confirmed_out_of_ear_status(wear_state):
    handler = OfbHonorFindEarbudsHandler()
    handler.driver = AsyncMock()
    handler.driver.send_package.side_effect = [
        HuaweiSppPackage(b"\x2b\x74", [(1, 1), (2, 1)]),
        HuaweiSppPackage(b"\x2b\x25", [(1, wear_state), (2, 0)]),
    ]
    with pytest.raises(OfbDriverError, match="Remove the selected earbud"):
        await handler.set_property("find_earbuds", "left", "true")
    assert [call.args[0].command_id for call in handler.driver.send_package.await_args_list] == [
        b"\x2b\x74", b"\x2b\x25",
    ]


@pytest.mark.asyncio
async def test_honor_ring_can_always_be_stopped():
    handler = OfbHonorFindEarbudsHandler()
    handler.driver = AsyncMock()
    handler.driver.get_property.return_value = {"right": "unknown"}
    mock_responses(handler, [
        HuaweiSppPackage(b"\x2b\x73", [(1, 2), (127, b"\0" * 4)]),
        HuaweiSppPackage(b"\x2b\x76", [(1, 0), (2, 0)]),
    ])
    await handler.set_property("find_earbuds", "right", "false")
    stop, read = [call.args[0] for call in handler.driver.send_package.await_args_list]
    assert stop.command_id == b"\x2b\x73"
    assert stop.parameters == {1: b"\x02", 2: b"\x00"}
    assert read.command_id == b"\x2b\x76"
    handler.driver.put_property.assert_awaited_once_with(
        "find_earbuds", None, {"left": "false", "right": "false"},
    )


@pytest.mark.asyncio
async def test_honor_ring_reads_state_after_missing_acknowledgement():
    handler = OfbHonorFindEarbudsHandler()
    handler.driver = AsyncMock()
    handler.driver.get_property.return_value = {}
    mock_responses(handler, [
        HuaweiSppPackage(b"\x2b\x74", [(1, 1)]),
        HuaweiSppPackage(b"\x2b\x25", [(1, 0)]),
        TimeoutError,
        HuaweiSppPackage(b"\x2b\x76", [(1, 1)]),
    ])

    await handler.set_property("find_earbuds", "left", "true")

    connection, wear, ring, read = [call.args[0] for call in handler.driver.send_package.await_args_list]
    assert (connection.command_id, wear.command_id, ring.command_id, read.command_id) == (
        b"\x2b\x74", b"\x2b\x25", b"\x2b\x73", b"\x2b\x76",
    )
    assert ring.parameters == {1: b"\x01", 2: b"\x01"}
    handler.driver.put_property.assert_awaited_once_with(
        "find_earbuds", None, {"left": "true"},
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("status_reply", [TimeoutError, HuaweiSppPackage(b"\x2b\x76", [(2, 0)])])
async def test_honor_ring_can_stop_after_start_ack_with_unreadable_status(status_reply):
    handler = OfbHonorFindEarbudsHandler()
    handler.driver = OfbDriverGeneric("test")
    await handler.driver.put_property("find_earbuds", None, {"left": "false", "right": "false"})
    mock_responses(handler, [
        HuaweiSppPackage(b"\x2b\x74", [(1, 1)]),
        HuaweiSppPackage(b"\x2b\x25", [(1, 0)]),
        HuaweiSppPackage(b"\x2b\x73", [(1, 1), (127, b"\0" * 4)]),
        status_reply,
        HuaweiSppPackage(b"\x2b\x73", [(1, 1), (127, b"\0" * 4)]),
        HuaweiSppPackage(b"\x2b\x76", [(1, 0), (2, 0)]),
    ])

    with pytest.raises((TimeoutError, OfbDriverError)):
        await handler.set_property("find_earbuds", "left", "true")
    assert await handler.driver.get_property("find_earbuds", "left") == "unknown"

    await handler.set_property("find_earbuds", "left", "false")
    stop, read = [call.args[0] for call in handler.driver.send_package.await_args_list[-2:]]
    assert stop.command_id == b"\x2b\x73"
    assert stop.parameters == {1: b"\x01", 2: b"\x00"}
    assert read.command_id == b"\x2b\x76"
    assert await handler.driver.get_property("find_earbuds", "left") == "false"


@pytest.mark.asyncio
async def test_honor_ring_discards_stale_status_after_reconnect_read_timeout():
    handler = OfbHonorFindEarbudsHandler()
    handler.driver = OfbDriverGeneric("test")
    await handler.driver.put_property("find_earbuds", None, {"left": "false", "right": "true"})
    handler.driver.send_package = AsyncMock(side_effect=TimeoutError)

    with pytest.raises(TimeoutError):
        await handler.on_init()

    assert await handler.driver.get_property("find_earbuds", None) == {"right": "unknown"}

    await handler.on_package(HuaweiSppPackage(b"\x2b\x77", [(2, 0)]))
    assert await handler.driver.get_property("find_earbuds", None) == {"right": "false"}


@pytest.mark.asyncio
async def test_honor_ring_snapshot_clears_missing_side_but_notification_preserves_it():
    handler = OfbHonorFindEarbudsHandler()
    handler.driver = OfbDriverGeneric("test")
    mock_responses(handler, [
        HuaweiSppPackage(b"\x2b\x76", [(1, 0), (2, 0)]),
        HuaweiSppPackage(b"\x2b\x76", [(1, 0)]),
        HuaweiSppPackage(b"\x2b\x76", []),
    ])

    await handler.on_init()
    await handler.on_package(HuaweiSppPackage(b"\x2b\x77", [(1, 1)]))
    assert await handler.driver.get_property("find_earbuds", None) == {"left": "true", "right": "false"}

    await handler.on_init()
    assert await handler.driver.get_property("find_earbuds", None) == {"left": "false"}

    await handler.on_init()
    assert await handler.driver.get_property("find_earbuds", None) == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("notification_last", [True, False])
async def test_honor_ring_applies_replies_and_notifications_in_receive_order(notification_last):
    read = HuaweiSppPackage.read_rq(b"\x2b\x76", [1]).to_bytes()
    reply = HuaweiSppPackage(b"\x2b\x76", [(1, 0), (2, 0)]).to_bytes()
    notification = HuaweiSppPackage(b"\x2b\x77", [(1, 1)]).to_bytes()
    packets = [reply, notification] if notification_last else [notification, reply]

    driver = FbDriverHuaweiGenericFixture([OfbHonorFindEarbudsHandler()], {read: packets})
    await driver.start()
    assert await driver.get_property("find_earbuds", "left") == ("true" if notification_last else "false")
    assert await driver.get_property("find_earbuds", "right") == "false"
