import json
from contextlib import suppress

from PyQt6.QtWidgets import QMessageBox
from qasync import asyncSlot

from openfreebuds import OfbEventKind
from openfreebuds.exceptions import OfbDriverError, OfbError
from openfreebuds.utils.logger import create_logger
from openfreebuds.utils.stupid_rpc import RemoteError
from openfreebuds_qt.app.module.common import OfbQtCommonModule
from openfreebuds_qt.designer.device_other import Ui_OfbQtDeviceOtherSettingsModule
from openfreebuds_qt.utils.core_event import OfbCoreEvent
from openfreebuds_qt.utils.qt_utils import blocked_signals, exec_msg_box_async, qt_error_handler

log = create_logger("OfbQtDeviceOtherSettingsModule")

LANGUAGE_OPTION_MAPPING = {
    "en-GB": "English (British)",
    "zh-CN": "Chinese"
}


class OfbQtDeviceOtherSettingsModule(Ui_OfbQtDeviceOtherSettingsModule, OfbQtCommonModule):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.lang_options: list[str] = []
        self._ring_device_generation = 0

        self.setupUi(self)
        self.find_root.hide()
        self.ring_warning.hide()

    async def update_ui(self, event: OfbCoreEvent):
        device_changed = event.kind_match(OfbEventKind.DEVICE_CHANGED)
        if event.kind_in([OfbEventKind.DEVICE_CHANGED, OfbEventKind.STATE_CHANGED]):
            self._ring_device_generation += 1
            self.ring_warning.hide()

        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_UpdateUi", self.ctx):
            if device_changed:
                auto_pause_visible = await self.ofb.get_property("config", "auto_pause") is not None
                low_latency_visible = await self.ofb.get_property("config", "low_latency") is not None
                service_language_visible = await self.ofb.get_property("service", "language") is not None

                self.auto_pause_root.setVisible(auto_pause_visible)
                self.low_latency_root.setVisible(low_latency_visible)
                self.service_language_root.setVisible(service_language_visible)

            if event.is_changed("config", "auto_pause"):
                with blocked_signals(self.auto_pause_toggle):
                    self.auto_pause_toggle.setChecked(await self.ofb.get_property("config", "auto_pause") == "true")

            if event.is_changed("config", "low_latency"):
                with blocked_signals(self.low_latency_toggle):
                    self.low_latency_toggle.setChecked(await self.ofb.get_property("config", "low_latency") == "true")
                    self.low_latency_toggle.setEnabled(True)

            if event.is_changed("service", "language_options"):
                options = await self.ofb.get_property("service", "language_options")
                if options is not None:
                    self.lang_options = options.split(",")
                    with blocked_signals(self.service_language_box):
                        self.service_language_box.clear()
                        self.service_language_box.addItems(
                            [LANGUAGE_OPTION_MAPPING.get(o, o) for o in self.lang_options]
                        )
                        self.service_language_box.setCurrentIndex(-1)

        if device_changed or event.is_changed("find_earbuds"):
            states = await self.ofb.get_property("find_earbuds") or {}
            left, right = states.get("left"), states.get("right")
            self.ring_left_button.setVisible(left in ("true", "false", "unknown"))
            self.ring_right_button.setVisible(right in ("true", "false", "unknown"))
            self.ring_left_button.setText(self.tr("Ring left earbud") if left == "false" else self.tr("Stop left earbud"))
            self.ring_right_button.setText(self.tr("Ring right earbud") if right == "false" else self.tr("Stop right earbud"))
            self.find_root.setVisible(not self.ring_left_button.isHidden() or not self.ring_right_button.isHidden())
            sections = self.auto_pause_root, self.low_latency_root, self.service_language_root, self.find_root
            self.list_item.setVisible(any(not section.isHidden() for section in sections))

    @asyncSlot()
    async def on_ring_left_clicked(self):
        await self._toggle_ring("left")

    @asyncSlot()
    async def on_ring_right_clicked(self):
        await self._toggle_ring("right")

    async def _toggle_ring(self, side: str):
        if not self.find_root.isEnabled():
            return
        self.find_root.setEnabled(False)
        self.ring_warning.hide()
        generation = self._ring_device_generation
        try:
            device = await self.ofb.get_device_tags()
            state = await self.ofb.get_property("find_earbuds", side)
            if state not in ("true", "false", "unknown"):
                return
            if state == "false":
                dialog = QMessageBox(
                    QMessageBox.Icon.Question, self.find_root.title(),
                    self.tr("The ring is loud. Remove the selected earbud before continuing."),
                    QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel, self,
                )
                dialog.setModal(True)
                dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
                try:
                    result = await exec_msg_box_async(dialog)
                finally:
                    dialog.deleteLater()
                if result != QMessageBox.StandardButton.Ok:
                    return
                if await self.ofb.get_property("find_earbuds", side) != state:
                    return

            if await self.ofb.get_device_tags() != device or generation != self._ring_device_generation:
                return
            await self.ofb.set_property("find_earbuds", side, json.dumps(state == "false"), device_address=device[1])
        except (OfbError, OSError, RemoteError) as error:
            log.warning("Could not change the %s earbud ring: %s", side, error)
            message = self.tr("Could not confirm the ring state on the earbuds.")
            if isinstance(error, OfbDriverError):
                message = str(error)
            self.ring_warning.setText(message)
            self.ring_warning.show()
        finally:
            self.find_root.setEnabled(True)
            with suppress(OfbError, OSError, RemoteError):
                await self.update_ui(OfbCoreEvent(OfbEventKind.PROPERTY_CHANGED, "find_earbuds"))

    @asyncSlot(bool)
    async def on_low_latency_toggle(self, value: bool):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_SetLowLatency", self.ctx):
            self.low_latency_toggle.setEnabled(False)
            await self.ofb.set_property("config", "low_latency", json.dumps(value))

    @asyncSlot(bool)
    async def on_auto_pause_toggle(self, value: bool):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_SetAutoPause", self.ctx):
            try:
                await self.ofb.set_property("config", "auto_pause", json.dumps(value))
            except (OfbError, OSError, RemoteError) as error:
                log.warning("Could not change wear detection: %s", error)
                with suppress(OfbError, OSError, RemoteError):
                    state = await self.ofb.get_property("config", "auto_pause")
                    with blocked_signals(self.auto_pause_toggle):
                        self.auto_pause_toggle.setChecked(state == "true")
                dialog = QMessageBox(
                    QMessageBox.Icon.Warning, self.auto_pause_root.title(),
                    self.tr("Could not confirm the wear detection setting on the earbuds."),
                    QMessageBox.StandardButton.Ok, self,
                )
                try:
                    await exec_msg_box_async(dialog)
                finally:
                    dialog.deleteLater()

    @asyncSlot(int)
    async def on_language_select(self, index: int):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_SetLanguage", self.ctx):
            await self.ofb.set_property("service", "language", self.lang_options[index])
