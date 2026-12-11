import json
from contextlib import suppress

from PIL import ImageQt
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QListWidgetItem, QMessageBox
from qasync import asyncSlot

from openfreebuds.exceptions import OfbError
from openfreebuds.utils.logger import create_logger
from openfreebuds.utils.stupid_rpc import RemoteError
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
        self._can_manage_devices = False
        self._can_disconnect_devices = False
        self._can_unpair_devices = False
        self._can_unpair_current_host = False
        self._current_host = ""
        self._device_action_in_progress = False
        self._refresh_in_progress = False

        self.setupUi(self)

    async def update_ui(self, event: OfbCoreEvent):
        async with qt_error_handler("OfbQtDualConnectModule_UpdateUi", self.ctx):
            # Setup visibility
            data = await self.ofb.get_property("dual_connect")
            self.list_item.setVisible(data is not None)
            if not data:
                self._can_manage_devices = False
                self._can_disconnect_devices = False
                self._can_unpair_devices = False
                self._can_unpair_current_host = False
                self._current_host = ""
                return
            self._can_manage_devices = data.get("manage_devices") != "false"
            self._can_disconnect_devices = data.get("disconnect_devices") == "true"
            self._can_unpair_devices = data.get("unpair_devices") == "true"
            self._can_unpair_current_host = data.get("unpair_current_host") == "true"
            self._current_host = data.get("current_host", "")
            if self._can_manage_devices and "devices" not in data:
                return

            # Setup global toggle
            if event.is_changed("dual_connect", "enabled"):
                with blocked_signals(self.global_toggle):
                    self.global_toggle.setChecked(data.get("enabled") == "true")

            if self._can_manage_devices:
                self.label_3.setText(self.tr("This page allows you to manage devices that are paired with your headphones."))
            elif self._can_unpair_devices:
                self.label_3.setText(self.tr("Disconnect or unpair devices here. Use Bluetooth settings to connect."))
            elif self._can_disconnect_devices:
                self.label_3.setText(self.tr("Use Bluetooth settings to connect. Select a connected device to disconnect it."))
            else:
                self.label_3.setText(self.tr("Turn multipoint on or off and view the paired devices."))
            self.button_toggle_connect.setVisible(self._can_manage_devices or self._can_disconnect_devices)
            for widget in (self.label_2, self.current_device_address,
                           self.current_device_auto_connect, self.current_device_prefered):
                widget.setVisible(self._can_manage_devices)
            self.button_unpair.setVisible(self._can_manage_devices or self._can_unpair_devices)

            if not event.is_changed("dual_connect", "devices") \
                    and not event.is_changed("dual_connect", "preferred_device"):
                if any(event.is_changed("dual_connect", prop)
                       for prop in ("current_host", "unpair_devices", "unpair_current_host")):
                    self._set_current_device(self._current_index)
                return

            # Setup devices list
            previous_index = self._current_index
            self._all_data = []
            with blocked_signals(self.devices_list):
                self.devices_list.clear()
                for addr, device in json.loads(data.get("devices", "{}")).items():
                    icon = create_dual_connect_icon(is_connected=device["connected"],
                                                    is_playing=device["playing"],
                                                    is_primary=device["preferred"])
                    self.devices_list.addItem(
                        QListWidgetItem(QIcon(ImageQt.toqpixmap(icon)), device["name"])
                    )
                    self._all_data.append((addr, device))
                index = min(max(previous_index, 0), len(self._all_data) - 1)
                self.devices_list.setCurrentRow(index)
            self._set_current_device(index)
            if not self._refresh_in_progress:
                self.refresh_button.setEnabled(True)

    def _set_current_device(self, index: int):
        self._current_index = index
        has_selection = 0 <= index < len(self._all_data)
        self.current_device_prefered.setEnabled(self._can_manage_devices and has_selection)
        if has_selection:
            self._update_current_device_view(*self._all_data[index])
        else:
            self.button_toggle_connect.setEnabled(False)
            self.button_unpair.setEnabled(False)
            self.current_device_name.clear()
            self.current_device_address.clear()
            self.current_device_auto_connect.setEnabled(False)

    async def _get_managed_device(self, addr: str | None = None):
        if not self._can_manage_devices:
            return None
        if addr is None:
            index = self.devices_list.currentRow()
            if not 0 <= index < len(self._all_data):
                return None
            addr = self._all_data[index][0]
        data = await self.ofb.get_property("dual_connect")
        if not data or data.get("manage_devices") == "false":
            return None
        devices = json.loads(data.get("devices", "{}"))
        if addr in devices:
            return addr, devices[addr]
        return None

    @asyncSlot()
    async def on_connect_toggle(self):
        async with qt_error_handler("OfbQtDualConnectModule_ToggleConnect", self.ctx):
            if self._can_disconnect_devices and not self._can_manage_devices:
                await self._change_selected_honor_device("disconnect")
                return
            selected = await self._get_managed_device()
            if selected is None:
                return
            addr, data = selected

            self.button_toggle_connect.setEnabled(False)
            await self.ofb.set_property(
                "dual_connect",
                f"{addr}:connected",
                json.dumps(not data["connected"])
            )

    async def _change_selected_honor_device(self, action: str):
        unpair = action == "unpair"
        button = self.button_unpair if unpair else self.button_toggle_connect
        if self._device_action_in_progress or not button.isEnabled():
            return
        addr, device = self._all_data[self._current_index]
        current_host = self._current_host
        unpair_current = unpair and addr == current_host
        self._device_action_in_progress = True
        self._set_current_device(self._current_index)
        try:
            _, device_address = await self.ofb.get_device_tags()
            detail = ""
            if unpair:
                title = self.tr("Unpair device")
                confirmation = self.tr("Unpair %1 from your headphones?")
                detail = self.tr("You'll need to pair this device again to reconnect it.")
                failure = self.tr("Could not confirm the device was unpaired.")
                if unpair_current:
                    confirmation = self.tr("Unpair this computer (%1)?")
                    detail = self.tr("Your headphones will disconnect. You'll need to pair them again in Bluetooth settings.")
            else:
                title = self.tr("Disconnect")
                confirmation = self.tr("Disconnect %1 from your headphones?")
                failure = self.tr("Could not confirm the device disconnected.")
                if addr == current_host:
                    confirmation = self.tr("Disconnect this computer (%1) from your headphones?")
                    detail = self.tr("Audio from this computer will stop, and OpenFreebuds will lose its connection. "
                                     "Use Bluetooth settings to reconnect your headphones.")
                elif not current_host:
                    detail = self.tr("If this is your computer, use Bluetooth settings to reconnect your headphones.")
            box = QMessageBox(
                QMessageBox.Icon.Question,
                title,
                confirmation.replace("%1", device["name"]),
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                self,
            )
            box.setTextFormat(Qt.TextFormat.PlainText)
            box.setInformativeText(detail)
            box.setModal(True)
            box.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if unpair_current:
                box.button(QMessageBox.StandardButton.Ok).setText(self.tr("Unpair"))
            result = await exec_msg_box_async(box)
            box.deleteLater()
            if result == QMessageBox.StandardButton.Ok:
                if unpair_current:
                    await self._unpair_current_host(addr, device_address)
                else:
                    await self._set_honor_property(action, addr, failure, device_address=device_address)
        finally:
            self._device_action_in_progress = False
            self._set_current_device(self._current_index)

    def _update_current_device_view(self, addr: str, data: dict):
        self.current_device_name.setText(data['name'])
        if self._can_manage_devices:
            self.current_device_address.setText(format_mac_address(addr))
        with blocked_signals(self.current_device_prefered):
            self.current_device_prefered.setChecked(data["preferred"])
        with blocked_signals(self.current_device_auto_connect):
            self.current_device_auto_connect.setEnabled(self._can_manage_devices and data.get("auto_connect") is not None)
            self.current_device_auto_connect.setChecked(data.get("auto_connect") or False)

        self.button_toggle_connect.setText(
            self.tr("Disconnect") if data["connected"] or not self._can_manage_devices else self.tr("Connect")
        )
        self.button_toggle_connect.setEnabled(
            self._can_manage_devices or (
                self._can_disconnect_devices and data["connected"] and not self._device_action_in_progress
            )
        )
        self.button_unpair.setEnabled(
            self._can_manage_devices or (
                self._can_unpair_devices and bool(self._current_host)
                and (addr != self._current_host or self._can_unpair_current_host)
                and not self._device_action_in_progress
            )
        )

    @asyncSlot(bool)
    async def on_set_preferred(self, state: bool):
        async with qt_error_handler("OfbQtDualConnectModule_SetPreferred", self.ctx):
            selected = await self._get_managed_device()
            if selected is None:
                return
            addr = selected[0] if state else "000000000000"
            self.current_device_prefered.setEnabled(False)
            await self.ofb.set_property("dual_connect", "preferred_device", addr)

    @asyncSlot(bool)
    async def on_set_auto_connect(self, state: bool):
        async with qt_error_handler("OfbQtDualConnectModule_AutoConnect", self.ctx):
            selected = await self._get_managed_device()
            if selected is None:
                return
            addr, data = selected
            if data.get("auto_connect") is None:
                return
            self.current_device_auto_connect.setEnabled(False)
            await self.ofb.set_property("dual_connect", f"{addr}:auto_connect",
                                        json.dumps(state))

    @asyncSlot(int)
    async def on_device_select(self, index: int):
        if index != self._current_index and index == self.devices_list.currentRow():
            self._set_current_device(index)

    @asyncSlot()
    async def on_refresh(self):
        if not self.refresh_button.isEnabled():
            return
        self.refresh_button.setEnabled(False)
        # The Huawei handler returns before the device-list update. HONOR awaits its reply.
        self._refresh_in_progress = not self._can_manage_devices
        try:
            if self._refresh_in_progress:
                await self._set_honor_property("refresh", "1", self.tr("Could not refresh the paired devices."))
            else:
                await self.ofb.set_property("dual_connect", "refresh", "1")
        finally:
            if self._refresh_in_progress:
                self._refresh_in_progress = False
                self.refresh_button.setEnabled(True)

    @asyncSlot()
    async def on_set_global_toggle(self):
        value = json.dumps(self.global_toggle.isChecked())
        if self._can_manage_devices:
            async with qt_error_handler("OfbQtDualConnectModule_GlobalToggle", self.ctx):
                await self.ofb.set_property("dual_connect", "enabled", value)
        elif self.global_toggle.isEnabled():
            self.global_toggle.setEnabled(False)
            try:
                await self._set_honor_property("enabled", value, self.tr("Could not confirm the multipoint setting."))
            finally:
                self.global_toggle.setEnabled(True)

    async def _set_honor_property(self, prop: str, value: str, warning: str, *, device_address: str | None = None):
        try:
            await self.ofb.set_property("dual_connect", prop, value, device_address=device_address)
        except (OfbError, OSError, RemoteError) as error:
            log.warning("Could not update Dual-connect %s: %s", prop, error)
            with suppress(OfbError, OSError, RemoteError):
                enabled = await self.ofb.get_property("dual_connect", "enabled")
                if enabled in ("true", "false"):
                    with blocked_signals(self.global_toggle):
                        self.global_toggle.setChecked(enabled == "true")
            box = QMessageBox(QMessageBox.Icon.Warning, self.tr("Dual-connect"), warning,
                              QMessageBox.StandardButton.Ok, self)
            box.finished.connect(box.deleteLater)
            box.open()

    async def _unpair_current_host(self, addr: str, device_address: str):
        icon = QMessageBox.Icon.Warning
        try:
            result = await self.ofb.set_property("dual_connect", "unpair_current", addr, device_address=device_address)
        except (OfbError, OSError, RemoteError) as error:
            log.warning("Could not unpair this computer: %s", error)
            message = self.tr("Could not unpair this computer. Check Bluetooth settings before trying again.")
        else:
            if result["local_pairing_removed"]:
                message = self.tr("This computer's saved Bluetooth pairing was cleared.")
                if result["earbuds_confirmed"]:
                    icon = QMessageBox.Icon.Information
            else:
                message = self.tr("Could not clear this computer's saved pairing. Use Forget in Bluetooth settings.")
            if not result["earbuds_confirmed"]:
                message += "\n\n" + self.tr("The headphones did not confirm that they removed the pairing.")
        box = QMessageBox(icon, self.tr("Unpair this computer"), message, QMessageBox.StandardButton.Ok, self.window())
        box.finished.connect(box.deleteLater)
        box.open()

    @asyncSlot()
    async def on_unpair(self):
        async with qt_error_handler("OfbQtDualConnectModule_Unpair", self.ctx):
            if self._can_unpair_devices and not self._can_manage_devices:
                await self._change_selected_honor_device("unpair")
                return
            selected = await self._get_managed_device()
            if selected is None:
                return
            addr, data = selected
            box = QMessageBox(
                QMessageBox.Icon.Question,
                self.tr("Unpair device"),
                self.tr("Do you really want to unpair %1 from your headphones?").replace("%1", data["name"]),
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                self
            )
            box.setModal(True)
            if await exec_msg_box_async(box) == QMessageBox.StandardButton.Ok \
                    and await self._get_managed_device(addr) is not None:
                await self.ofb.set_property("dual_connect", f"{addr}:name", "")
