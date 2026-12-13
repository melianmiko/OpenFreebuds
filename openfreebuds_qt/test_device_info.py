"""Device-info field formatting tests."""
from openfreebuds_qt.app.module.device_info import _format_mac


def test_little_endian_mac_fields():
    assert _format_mac("82e61b79e5c0") == "C0:E5:79:1B:E6:82"
    assert _format_mac("956c4579e5c0") == "C0:E5:79:45:6C:95"
    assert _format_mac("e1914579e5c0") == "C0:E5:79:45:91:E1"
    assert _format_mac("b8cd64340100") == "00:01:34:64:CD:B8"
    assert _format_mac("4c1865340100") == "00:01:34:65:18:4C"


def test_mac_formatter_rejects_non_mac_values():
    assert _format_mac("01") is None
    assert _format_mac("") is None
