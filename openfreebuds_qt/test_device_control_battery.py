"""Battery slot visibility for case-less devices (smart glasses)."""

import pytest
from PyQt6.QtWidgets import QMainWindow

from openfreebuds_qt.app.helper.device_control_view_helper import OfbQtDeviceControlViewHelper
from openfreebuds_qt.designer.main_window import Ui_OfbMainWindowDesign


class _FakeCtx:
    ofb = None

    def palette(self):
        from PyQt6.QtWidgets import QApplication
        return QApplication.palette()


@pytest.fixture(scope="module")
def qt_app():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app


class _Host(QMainWindow):
    # Generated UI connects these to the real main window
    def on_exit(self):
        pass

    def on_hide_update(self):
        pass

    def on_check_updates(self):
        pass


def _helper():
    host = _Host()
    ui = Ui_OfbMainWindowDesign()
    ui.setupUi(host)
    host.show()
    return host, OfbQtDeviceControlViewHelper(_FakeCtx(), ui)


@pytest.mark.asyncio
async def test_battery_slots_split_without_case(qt_app):
    host, helper = _helper()
    try:
        await helper._update_battery({"left": "80", "right": "79"})
        assert not helper.ui.batt_l_root.isHidden()
        assert not helper.ui.batt_r_root.isHidden()
        # No charging case on smart glasses, so no case slot
        assert helper.ui.batt_c_root.isHidden()
        assert helper.ui.batt_l_text.text().startswith("80%")
        assert helper.ui.batt_r_text.text().startswith("79%")
    finally:
        host.deleteLater()


@pytest.mark.asyncio
async def test_battery_slots_tws_with_case(qt_app):
    host, helper = _helper()
    try:
        await helper._update_battery({"left": "80", "right": "79", "case": "60"})
        assert not helper.ui.batt_l_root.isHidden()
        assert not helper.ui.batt_r_root.isHidden()
        assert not helper.ui.batt_c_root.isHidden()
        assert helper.ui.batt_c_text.text().startswith("60%")
    finally:
        host.deleteLater()


@pytest.mark.asyncio
async def test_battery_slots_single_global(qt_app):
    host, helper = _helper()
    try:
        await helper._update_battery({"global": "55"})
        assert helper.ui.batt_l_root.isHidden()
        assert helper.ui.batt_r_root.isHidden()
        assert not helper.ui.batt_c_root.isHidden()
        assert helper.ui.batt_c_text.text().startswith("55%")
    finally:
        host.deleteLater()
