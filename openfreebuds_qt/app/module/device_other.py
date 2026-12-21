import json
from functools import partial

from PyQt6.QtWidgets import QGroupBox, QHBoxLayout, QMessageBox, QPushButton
from qasync import asyncSlot

from openfreebuds import OfbEventKind
from openfreebuds_qt.utils.core_event import OfbCoreEvent
from openfreebuds_qt.app.module.common import OfbQtCommonModule
from openfreebuds_qt.utils.qt_utils import blocked_signals, exec_msg_box_async, qt_error_handler
from openfreebuds_qt.designer.device_other import Ui_OfbQtDeviceOtherSettingsModule

LANGUAGE_OPTION_MAPPING = {
    "en-GB": "English (British)",
    "zh-CN": "Chinese"
}


class OfbQtDeviceOtherSettingsModule(Ui_OfbQtDeviceOtherSettingsModule, OfbQtCommonModule):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.lang_options: list[str] = []

        self.setupUi(self)
        self.find_root = QGroupBox(self.tr("Find earbuds"), self)
        layout = QHBoxLayout(self.find_root)
        self.ring_buttons = {"left": QPushButton(), "right": QPushButton()}
        for side, button in self.ring_buttons.items():
            layout.addWidget(button)
            button.clicked.connect(partial(self._toggle_ring, side))
        self.verticalLayout.insertWidget(self.verticalLayout.count() - 1, self.find_root)
        self.find_root.hide()

    @asyncSlot(str)
    async def _toggle_ring(self, side):
        button = self.ring_buttons[side]
        if not button.isEnabled() or button.isHidden():
            return
        device = self._ring_device
        button.setEnabled(False)
        try:
            start = self._ring_state[side] == "false"
            if start:
                dialog = QMessageBox(QMessageBox.Icon.Warning, self.find_root.title(),
                                     self.tr("The ring is loud. Remove the earbud before continuing."),
                                     QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel, self)
                dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
                result = await exec_msg_box_async(dialog)
                dialog.deleteLater()
                if result != QMessageBox.StandardButton.Ok or self._ring_state.get(side) != "false":
                    return
            if device == await self.ofb.get_device_tags():
                await self.set_device_property("find_earbuds", side, json.dumps(start))
        finally:
            button.setEnabled(True)

    async def update_ui(self, event: OfbCoreEvent):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_UpdateUi", self.ctx):
            if event.kind_match(OfbEventKind.DEVICE_CHANGED):
                # Visibility setup
                self._ring_device = await self.ofb.get_device_tags()
                auto_pause_visible = await self.ofb.get_property("config", "auto_pause") is not None
                low_latency_visible = await self.ofb.get_property("config", "low_latency") is not None
                service_language_visible = await self.ofb.get_property("service", "language") is not None
                adaptive_audio_visible = await self.ofb.get_property("config", "adaptive_audio") is not None
                conversation_visible = await self.ofb.get_property("config", "conversation_awareness") is not None
                alone_noise_visible = await self.ofb.get_property("config", "alone_noise") is not None

                self.auto_pause_root.setVisible(auto_pause_visible)
                self.low_latency_root.setVisible(low_latency_visible)
                self.service_language_root.setVisible(service_language_visible)
                self.adaptive_audio_root.setVisible(adaptive_audio_visible)
                self.conversation_awareness_root.setVisible(conversation_visible)
                self.alone_noise_root.setVisible(alone_noise_visible)

            if event.kind_match(OfbEventKind.DEVICE_CHANGED) or event.is_changed("find_earbuds"):
                self._ring_state = await self.ofb.get_property("find_earbuds") or {}
                for side, button in self.ring_buttons.items():
                    button.setVisible(side in self._ring_state)
                    start = self._ring_state.get(side) == "false"
                    if side == "left":
                        button.setText(self.tr("Ring left earbud") if start else self.tr("Stop left earbud"))
                    else:
                        button.setText(self.tr("Ring right earbud") if start else self.tr("Stop right earbud"))
                self.find_root.setVisible(bool(self._ring_state))
                self.list_item.setVisible(any(not box.isHidden() for box in self.findChildren(QGroupBox)))

            if event.is_changed("config", "auto_pause"):
                with blocked_signals(self.auto_pause_toggle):
                    self.auto_pause_toggle.setChecked(await self.ofb.get_property("config", "auto_pause") == "true")

            if event.is_changed("config", "low_latency"):
                with blocked_signals(self.low_latency_toggle):
                    self.low_latency_toggle.setChecked(await self.ofb.get_property("config", "low_latency") == "true")
                    self.low_latency_toggle.setEnabled(True)

            if event.is_changed("config", "adaptive_audio"):
                with blocked_signals(self.adaptive_audio_toggle):
                    self.adaptive_audio_toggle.setChecked(
                        await self.ofb.get_property("config", "adaptive_audio") == "true"
                    )

            if event.is_changed("config", "conversation_awareness"):
                with blocked_signals(self.conversation_awareness_toggle):
                    self.conversation_awareness_toggle.setChecked(
                        await self.ofb.get_property("config", "conversation_awareness") == "true"
                    )

            if event.is_changed("config", "alone_noise"):
                with blocked_signals(self.alone_noise_toggle):
                    self.alone_noise_toggle.setChecked(
                        await self.ofb.get_property("config", "alone_noise") == "true"
                    )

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

    @asyncSlot(bool)
    async def on_low_latency_toggle(self, value: bool):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_SetLowLatency", self.ctx):
            self.low_latency_toggle.setEnabled(False)
            await self.ofb.set_property("config", "low_latency", json.dumps(value))

    @asyncSlot(bool)
    async def on_auto_pause_toggle(self, value: bool):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_SetAutoPause", self.ctx):
            await self.set_device_property("config", "auto_pause", json.dumps(value))

    @asyncSlot(bool)
    async def on_adaptive_audio_toggle(self, value: bool):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_SetAdaptiveAudio", self.ctx):
            await self.ofb.set_property("config", "adaptive_audio", json.dumps(value))

    @asyncSlot(bool)
    async def on_conversation_awareness_toggle(self, value: bool):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_SetConversationAwareness", self.ctx):
            await self.ofb.set_property("config", "conversation_awareness", json.dumps(value))

    @asyncSlot(bool)
    async def on_alone_noise_toggle(self, value: bool):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_SetAloneNoise", self.ctx):
            await self.ofb.set_property("config", "alone_noise", json.dumps(value))

    @asyncSlot(int)
    async def on_language_select(self, index: int):
        async with qt_error_handler("OfbQtDeviceOtherSettingsModule_SetLanguage", self.ctx):
            await self.ofb.set_property("service", "language", self.lang_options[index])
