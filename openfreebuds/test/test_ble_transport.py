import pytest

from openfreebuds.driver.generic.ble_transport import BleakBleTransport
from openfreebuds.driver.huawei.box_find import (
    BOX_ADV_SERVICE_UUID,
    BOX_RX_UUID,
    BOX_SERVICE_UUID,
    BOX_TX_UUID,
)


class _Device:
    address = "c0:e5:79:1b:e6:82"
    name = None


class _Advertisement:
    local_name = "盒子"
    service_data = {
        BOX_ADV_SERVICE_UUID.upper(): b"\x00\x14\x00\x01\x06\xc0\xe5\x79\x45\x6c\x95\x02\x01\x42",
        BOX_SERVICE_UUID.upper(): b"\x00",
    }


class _FakeScanner:
    def __init__(self, detection_callback=None, **_kwargs):
        self._callback = detection_callback

    async def __aenter__(self):
        self._callback(_Device(), _Advertisement())
        return self

    async def __aexit__(self, *_exc):
        return False


@pytest.mark.asyncio
async def test_scan_uses_advertised_service_uuid(monkeypatch):
    """The case advertises 0xFDEE while its GATT service is 0xED43; filtering by GATT drops every packet."""
    import bleak

    monkeypatch.setattr(bleak, "BleakScanner", _FakeScanner)
    transport = BleakBleTransport(
        BOX_SERVICE_UUID, BOX_TX_UUID, BOX_RX_UUID, BOX_ADV_SERVICE_UUID)

    ads = await transport.scan(0.01)

    assert len(ads) == 1
    assert ads[0].address == "C0:E5:79:1B:E6:82"
    assert ads[0].service_data[BOX_ADV_SERVICE_UUID].startswith(b"\x00\x14\x00")
