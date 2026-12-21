import json

from PIL import ImageQt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QListWidgetItem, QMessageBox
from qasync import asyncSlot

from openfreebuds import OfbEventKind
from openfreebuds.utils.logger import create_logger
from openfreebuds_qt.utils.core_event import OfbCoreEvent
from openfreebuds_qt.app.module.common import OfbQtCommonModule
from openfreebuds_qt.utils import blocked_signals, exec_msg_box_async, qt_error_handler, format_mac_address
from openfreebuds_qt.designer.dual_connect import Ui_OfbQtDualConnectModule
from openfreebuds_qt.utils.icon import create_dual_connect_icon

log = create_logger("OfbQtDualConnectModule")


class OfbQtDualConnectModule(Ui_OfbQtDualConnectModule, OfbQtCommonModule):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._current_index: int = -1
        self._all_data: list[tuple[str, dict]] = []
        self._device = None

        self.setupUi(self)

    async def update_ui(self, event: OfbCoreEvent):
        async with qt_error_handler("OfbQtDualConnectModule_UpdateUi", self.ctx):
            if not event.is_changed("dual_connect") and not event.kind_match(OfbEventKind.DEVICE_CHANGED):
                return
            device = await self.ofb.get_device_tags()
            data = await self.ofb.get_property("dual_connect") or {}
            self.list_item.setVisible(bool(data))

            with blocked_signals(self.global_toggle):
                self.global_toggle.setChecked(data.get("enabled") == "true")

            # Setup devices list
            self._device = device
            selected = self._all_data[self._current_index][0] if self._current_index >= 0 else None
            self.devices_list.clear()
            self._all_data = list(json.loads(data.get("devices", "{}")).items())
            selection = 0
            for index, (addr, data) in enumerate(self._all_data):
                if addr == selected:
                    selection = index
                icon = create_dual_connect_icon(is_connected=data["connected"],
                                                is_playing=data["playing"],
                                                is_primary=data.get("preferred", False))
                self.devices_list.addItem(
                    QListWidgetItem(QIcon(ImageQt.toqpixmap(icon)), data["name"])
                )

            if self._all_data:
                self.devices_list.setCurrentRow(selection)
            else:
                self.on_device_select(-1)
            self.button_toggle_connect.setEnabled(True)
            self.current_device_prefered.setEnabled(True)
            self.refresh_button.setEnabled(True)

    @asyncSlot()
    async def on_connect_toggle(self):
        async with qt_error_handler("OfbQtDualConnectModule_ToggleConnect", self.ctx):
            # Double-clicking a row also invokes this slot.
            button = self.button_toggle_connect
            if self._current_index < 0 or button.isHidden() or not button.isEnabled():
                return
            addr, data = self._all_data[self._current_index]

            if self._device == await self.ofb.get_device_tags():
                button.setEnabled(False)
                await self.set_device_property("dual_connect", f"{addr}:connected", json.dumps(not data["connected"]))

    def _update_current_device_view(self, addr: str, data: dict):
        self.current_device_name.setText(data['name'])
        mac = data.get("mac", addr)
        self.label_2.setVisible(mac is not None)
        self.current_device_address.setVisible(mac is not None)
        self.current_device_address.setText(format_mac_address(mac) if mac else "")
        self.button_toggle_connect.setVisible(data.get("can_toggle", True))
        self.button_unpair.setVisible(data.get("can_unpair", True))
        self.current_device_prefered.setVisible("preferred" in data)
        self.current_device_auto_connect.setVisible("auto_connect" in data)
        with blocked_signals(self.current_device_prefered):
            self.current_device_prefered.setChecked(data.get("preferred", False))
        with blocked_signals(self.current_device_auto_connect):
            self.current_device_auto_connect.setEnabled(data.get("auto_connect") is not None)
            self.current_device_auto_connect.setChecked(data.get("auto_connect") or False)

        self.button_toggle_connect.setText(
            self.tr("Disconnect") if data["connected"] else self.tr("Connect")
        )

    @asyncSlot(bool)
    async def on_set_preferred(self, state: bool):
        async with qt_error_handler("OfbQtDualConnectModule_SetPreferred", self.ctx):
            addr = "000000000000" if not state else self._all_data[self._current_index][0]
            self.current_device_prefered.setEnabled(False)
            await self.ofb.set_property("dual_connect", "preferred_device", addr)

    @asyncSlot(bool)
    async def on_set_auto_connect(self, state: bool):
        async with qt_error_handler("OfbQtDualConnectModule_AutoConnect", self.ctx):
            addr = self._all_data[self._current_index][0]
            self.current_device_auto_connect.setEnabled(False)
            await self.ofb.set_property("dual_connect", f"{addr}:auto_connect",
                                        json.dumps(state))

    def on_device_select(self, index: int):
        self._current_index = index
        self.widget_2.setVisible(index >= 0)
        self.widget_3.setVisible(index >= 0)
        if index >= 0:
            self._update_current_device_view(*self._all_data[index])
        else:
            self.current_device_prefered.hide()
            self.current_device_auto_connect.hide()

    @asyncSlot()
    async def on_refresh(self):
        self.refresh_button.setEnabled(False)
        await self.set_device_property("dual_connect", "refresh", "1")

    @asyncSlot()
    async def on_set_global_toggle(self):
        async with qt_error_handler("OfbQtDualConnectModule_GlobalToggle", self.ctx):
            await self.set_device_property("dual_connect", "enabled", json.dumps(self.global_toggle.isChecked()))

    @asyncSlot()
    async def on_unpair(self):
        async with qt_error_handler("OfbQtDualConnectModule_Unpair", self.ctx):
            if self._current_index < 0 or self.button_unpair.isHidden():
                return
            addr, data = self._all_data[self._current_index]
            device = self._device
            box = QMessageBox(
                QMessageBox.Icon.Question,
                self.tr("Unpair device"),
                self.tr("Do you really want to unpair %1 from your headphones?").replace("%1", data["name"]),
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                self
            )
            box.setModal(True)
            if await exec_msg_box_async(box) != QMessageBox.StandardButton.Ok:
                return
            if device == await self.ofb.get_device_tags():
                await self.set_device_property("dual_connect", f"{addr}:name", "")
