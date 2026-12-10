import asyncio
import json
from contextlib import suppress

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QFileDialog, QInputDialog, QMenu, QMessageBox, QSlider, QWidget
from qasync import asyncSlot

from openfreebuds import OfbEventKind
from openfreebuds.exceptions import OfbError, OfbTooManyItemsError
from openfreebuds.utils.logger import create_logger
from openfreebuds.utils.stupid_rpc import RemoteError
from openfreebuds_qt.app.module.common import OfbQtCommonModule
from openfreebuds_qt.designer.sound_quality import Ui_OfbQtSoundQualityModule
from openfreebuds_qt.qt_i18n import get_eq_preset_names
from openfreebuds_qt.utils import get_img_colored
from openfreebuds_qt.utils.async_dialog import run_dialog_async
from openfreebuds_qt.utils.core_event import OfbCoreEvent
from openfreebuds_qt.utils.qt_utils import fill_combo_box, blocked_signals, exec_msg_box_async, qt_error_handler

log = create_logger("OfbQtSoundQualityModule")


class OfbQtSoundQualityModule(Ui_OfbQtSoundQualityModule, OfbQtCommonModule):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.eq_preset_option_names = get_eq_preset_names()
        self.awareness_option_names = {
            "ambient": self.tr("Ambient mode"),
            "voice_boost": self.tr("Voice boost"),
        }

        self.menu_actions = [
            (self.tr("New preset…"), self.new_preset),
            (self.tr("Delete…"), self.delete_preset),
            (None, None),
            (self.tr("Export to file…"), self.export_file),
            (self.tr("Load file…"), self.load_file),
        ]

        self.dialog_preset_copy = QMessageBox(QMessageBox.Icon.Information,
                             self.tr("Notice"),
                             self.tr("This preset isn't available in your device, it will be created as "
                                     "custom preset."),
                             QMessageBox.StandardButton.Ok)
        self.dialog_preset_copy.setWindowModality(Qt.WindowModality.WindowModal)

        self.dialog_too_many_presets = QMessageBox(QMessageBox.Icon.Critical,
                             self.tr("Failed"),
                             self.tr("Can't create: too many custom preset created in device."),
                             QMessageBox.StandardButton.Ok)
        self.dialog_too_many_presets.setWindowModality(Qt.WindowModality.WindowModal)

        self._eq_last_options: list[str] = []
        self._eq_rows: list[QSlider] = []
        self._last_preset_data: list[int] = []
        self._last_copy_options: list[str] = []

        self.setupUi(self)

        self.awareness_root.hide()
        self.spatial_audio_toggle.hide()

        self.undo_btn.setIcon(
            QIcon(get_img_colored("undo", self.palette().text().color().getRgb()))
        )

        self.custom_menu = QMenu()
        self.custom_edit_button.setMenu(self.custom_menu)
        for name, action in self.menu_actions:
            if name is None:
                self.custom_menu.addSeparator()
            else:
                # noinspection PyUnresolvedReferences
                self.custom_menu.addAction(name).triggered.connect(action)

        for i in range(10):
            self._add_slider(i)
        self.custom_eq.setVisible(False)

    def _add_slider(self, i):
        lock = asyncio.Lock()

        @asyncSlot(int)
        async def _on_change(value: int):
            if lock.locked():
                return
            async with lock:
                self._last_preset_data[i] = value
                await self.ofb.set_property("sound", "equalizer_rows",
                                            json.dumps(self._last_preset_data))

        slider = QSlider(Qt.Orientation.Vertical, self.custom_eq_rows)
        slider.setRange(-60, 60)
        slider.setTickPosition(QSlider.TickPosition.TicksBothSides)
        slider.setTickInterval(5)
        slider.setToolTip("0")
        # noinspection PyUnresolvedReferences
        slider.valueChanged.connect(_on_change)
        self.custom_eq_rows_layout.addWidget(slider)
        self._eq_rows.append(slider)

    async def update_ui(self, event: OfbCoreEvent):
        sound = await self.ofb.get_property("sound")
        self.list_item.setVisible(sound is not None)
        refresh_controls = event.kind_match(OfbEventKind.DEVICE_CHANGED) or sound is None
        if refresh_controls or event.is_changed("sound", "spatial_audio"):
            spatial = (sound or {}).get("spatial_audio")
            self.spatial_audio_toggle.setVisible(spatial in ("true", "false"))
            with blocked_signals(self.spatial_audio_toggle):
                self.spatial_audio_toggle.setChecked(spatial == "true")

        if (refresh_controls or event.is_changed("sound", "awareness_mode")
                or event.is_changed("sound", "awareness_mode_options")):
            awareness = (sound or {}).get("awareness_mode")
            options = (sound or {}).get("awareness_mode_options")
            visible = bool(awareness and options)
            self.awareness_root.setVisible(visible)
            fill_combo_box(self.awareness_box, options.split(",") if visible else [],
                           self.awareness_option_names, awareness)

        if sound is None:
            return

        self.custom_edit_button.setVisible(int(sound.get("equalizer_max_custom_modes", "0")) > 0)
        self.save_panel.setVisible(not json.loads(sound.get("equalizer_saved", "true")))

        if event.is_changed("sound", "quality_preference"):
            value = sound.get("quality_preference")
            self.sq_root.setVisible(value is not None)
            if value == "sqp_connectivity":
                self.sq_radio_connection.setChecked(True)
            elif value == "sqp_quality":
                self.sq_radio_sound.setChecked(True)
            else:
                self.sq_radio_sound.setChecked(False)
                self.sq_radio_connection.setChecked(False)

        if event.is_changed("sound", "equalizer_preset"):
            value = sound.get("equalizer_preset")
            options = sound.get("equalizer_preset_options")
            copy_options = sound.get("equalizer_preset_create_options")
            self.eq_root.setVisible(value is not None and options is not None)
            if copy_options is not None:
                self._last_copy_options = list(copy_options.split(","))
            if options is not None:
                self._eq_last_options = list(options.split(","))
                fill_combo_box(self.eq_preset_box, self._eq_last_options, self.eq_preset_option_names, value)

        if event.is_changed("sound", "equalizer_rows"):
            rows = json.loads(sound.get("equalizer_rows") or "null")
            self.custom_eq.setVisible(rows is not None)
            if rows is not None:
                self._last_preset_data = rows
                for i, value in enumerate(rows):
                    with blocked_signals(self._eq_rows[i]):
                        self._eq_rows[i].setValue(value)
                        self._eq_rows[i].setToolTip(str(value))

    @asyncSlot(bool)
    async def on_spatial_audio_toggle(self, enabled: bool):
        if not self.spatial_audio_toggle.isHidden():
            await self._set_sound_property(self.spatial_audio_toggle, "spatial_audio", json.dumps(enabled),
                                           self.spatial_audio_toggle.text())

    @asyncSlot(int)
    async def on_awareness_change(self, index: int):
        value = self.awareness_box.itemData(index)
        if value is not None and not self.awareness_root.isHidden():
            await self._set_sound_property(self.awareness_box, "awareness_mode", value, self.awareness_root.title())

    async def _set_sound_property(self, control: QWidget, prop: str, value: str, title: str):
        if not control.isEnabled():
            return
        control.setEnabled(False)
        try:
            await self.ofb.set_property("sound", prop, value)
        except (OfbError, OSError, RemoteError) as error:
            log.warning("Could not change %s: %s", prop, error)
            with suppress(OfbError, OSError, RemoteError):
                await self.update_ui(OfbCoreEvent(OfbEventKind.PROPERTY_CHANGED, "sound", prop))
            if isinstance(error, OfbTooManyItemsError):
                self.dialog_too_many_presets.show()
            else:
                dialog = QMessageBox(
                    QMessageBox.Icon.Warning, title,
                    self.tr("Could not confirm the setting on the earbuds."),
                    QMessageBox.StandardButton.Ok, self,
                )
                dialog.setModal(True)
                try:
                    await exec_msg_box_async(dialog)
                finally:
                    dialog.deleteLater()
        finally:
            control.setEnabled(True)

    @asyncSlot()
    async def on_custom_save(self):
        async with qt_error_handler("OfbQtSoundQualityModule_EqCustomSave", self.ctx):
            await self.ofb.set_property("sound", "equalizer_saved", "true")

    @asyncSlot()
    async def on_custom_reset(self):
        async with qt_error_handler("OfbQtSoundQualityModule_EqCustomReset", self.ctx):
            await self.ofb.set_property("sound", "equalizer_saved", "false")

    @asyncSlot()
    async def on_sq_set_connectivity(self):
        async with qt_error_handler("OfbQtSoundQualityModule_SetConnectivity", self.ctx):
            await self.ofb.set_property("sound", "quality_preference", "sqp_connectivity")

    @asyncSlot()
    async def on_sq_set_quality(self):
        async with qt_error_handler("OfbQtSoundQualityModule_SetQuality", self.ctx):
            await self.ofb.set_property("sound", "quality_preference", "sqp_quality")

    @asyncSlot(int)
    async def on_eq_preset_change(self, index: int):
        if not 0 <= index < len(self._eq_last_options):
            return
        value = self._eq_last_options[index]

        if value in self._last_copy_options:
            self.dialog_preset_copy.show()

        await self._set_sound_property(self.eq_preset_box, "equalizer_preset", value, self.eq_root.title())

    @asyncSlot()
    async def new_preset(self):
        async with qt_error_handler("OfbQtSoundQualityModule_NewPreset", self.ctx):
            try:
                dialog = QInputDialog(self)
                dialog.setWindowModality(Qt.WindowModality.WindowModal)
                dialog.setInputMode(QInputDialog.InputMode.TextInput)
                dialog.setWindowTitle(self.tr("Create new equalizer preset"))
                dialog.setLabelText(self.tr("Enter new preset name:"))
                if not await run_dialog_async(dialog):
                    return False

                log.info(f"Create new mode with name {dialog.textValue()}")
                await self.ofb.set_property("sound", "equalizer_preset", dialog.textValue())
                return True
            except OfbTooManyItemsError:
                self.dialog_too_many_presets.show()
                return False

    @asyncSlot()
    async def delete_preset(self):
        if await self.ofb.get_property("sound", "equalizer_rows") is None:
            return

        async with qt_error_handler("OfbQtSoundQualityModule_DeletePreset", self.ctx):
            dialog = QMessageBox(QMessageBox.Icon.Question,
                                 self.tr("Delete equalizer mode?"),
                                 self.tr("Will delete following mode:") + "\n" + self.eq_preset_box.currentText(),
                                 QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
                                 self)
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
            if not await run_dialog_async(dialog):
                return

            log.info(f"Delete mode with name {self.eq_preset_box.currentText()}")
            await self.ofb.set_property("sound", "equalizer_rows", "null")

    @asyncSlot()
    async def export_file(self):
        if await self.ofb.get_property("sound", "equalizer_rows") is None:
            return

        async with qt_error_handler("OfbQtSoundQualityModule_ExportFile", self.ctx):
            dialog = QFileDialog(self, self.tr("Save equalizer preset to file…"))
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
            if not await run_dialog_async(dialog):
                return
            paths = dialog.selectedFiles()
            if len(paths) < 1:
                return

            with open(paths[0], "w") as f:
                f.write(await self.ofb.get_property("sound", "equalizer_rows"))

    @asyncSlot()
    async def load_file(self):
        async with qt_error_handler("OfbQtSoundQualityModule_LoadFile", self.ctx):
            dialog = QFileDialog(self, self.tr("Load equalizer preset from file…"))
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptOpen)
            if not await run_dialog_async(dialog):
                return
            paths = dialog.selectedFiles()
            if len(paths) < 1:
                return

            with open(paths[0], "r") as f:
                data = f.read()

            if not await self.new_preset():
                return
            await asyncio.sleep(0.5)
            await self.ofb.set_property("sound", "equalizer_rows", data)
            await asyncio.sleep(0.25)
            await self.ofb.set_property("sound", "equalizer_saved", "true")
