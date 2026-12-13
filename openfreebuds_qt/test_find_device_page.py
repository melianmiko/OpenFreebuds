"""Offscreen checks for the find-device page visibility and case battery row."""
import asyncio
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QWidget

from openfreebuds import OfbEventKind
from openfreebuds_qt.app.module.find_device import OfbQtFindDeviceModule
from openfreebuds_qt.app.widget import OfbQListItem
from openfreebuds_qt.utils.core_event import OfbCoreEvent


class _FakeOfb:
    def __init__(self, props=None):
        self.props = props or {}

    async def get_property(self, group, prop=None, fallback=None):
        return self.props.get((group, prop))

    async def set_property(self, group, prop, value):
        return True


def _build(props):
    app = QApplication.instance() or QApplication([])
    root = QWidget()
    ctx = SimpleNamespace(ofb=_FakeOfb(props), main_window=root, exit=lambda *_: None)
    module = OfbQtFindDeviceModule(root, ctx)
    module.list_item = OfbQListItem(root, "Find device")
    asyncio.run(module.update_ui(OfbCoreEvent(OfbEventKind.DEVICE_CHANGED)))
    return app, module


def test_page_shows_when_any_find_feature_is_supported():
    _, module = _build({
        ("config", "find_earbud_supported"): "true",
        ("config", "find_box_supported"): "true",
    })
    assert not module.find_earbud_root.isHidden()
    assert not module.find_box_root.isHidden()
    assert not module.list_item.isHidden()


def test_page_hides_when_no_find_feature_is_supported():
    _, module = _build({
        ("config", "find_earbud_supported"): "false",
        ("config", "find_box_supported"): "false",
    })
    assert module.find_earbud_root.isHidden()
    assert module.find_box_root.isHidden()
    assert module.list_item.isHidden()


def test_case_only_page_still_shows_box_section():
    _, module = _build({
        ("config", "find_earbud_supported"): "false",
        ("config", "find_box_supported"): "true",
    })
    assert module.find_earbud_root.isHidden()
    assert not module.find_box_root.isHidden()


def test_box_section_shows_when_handler_exists_before_salt():
    _, module = _build({
        ("config", "find_earbud_supported"): "false",
        ("config", "find_box_available"): "true",
        ("config", "find_box_supported"): "false",
    })
    assert module.find_earbud_root.isHidden()
    assert not module.find_box_root.isHidden()
    assert not module.list_item.isHidden()
    assert not module.box_ring_button.isEnabled()
    assert "Unable" in module.box_ring_status.text()


def test_case_battery_row_uses_broadcast_level():
    _, module = _build({
        ("config", "find_box_supported"): "true",
        ("state", "box_present"): "true",
        ("state", "box_battery_level"): "5",
        ("state", "box_left_in_box"): "true",
        ("state", "box_right_in_box"): "false",
    })
    assert not module.box_battery_row.isHidden()
    assert module.box_battery_bar.value() == 5
    assert module.box_battery_bar.maximum() == 7
    assert "in the case" in module.box_in_box_label.text()
    assert "not in the case" in module.box_in_box_label.text()


def test_case_address_from_device_info_is_displayed():
    _, module = _build({
        ("config", "find_box_supported"): "true",
        ("state", "box_mac"): "C0:E5:79:1B:E6:82",
    })
    assert not module.box_mac_label.isHidden()
    assert "C0:E5:79:1B:E6:82" in module.box_mac_label.text()


def test_case_address_label_is_hidden_without_device_info_mac():
    _, module = _build({
        ("config", "find_box_supported"): "true",
    })
    assert module.box_mac_label.isHidden()
