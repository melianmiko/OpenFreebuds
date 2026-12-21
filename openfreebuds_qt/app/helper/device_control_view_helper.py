import asyncio
from typing import Optional

from PyQt6.QtCore import pyqtSlot
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication
from qasync import asyncSlot

from openfreebuds import OfbEventKind, IOpenFreebuds
from openfreebuds.utils import reverse_dict
from openfreebuds_qt.designer.main_window import Ui_OfbMainWindowDesign
from openfreebuds_qt.generic import IOfbQtApplication
from openfreebuds_qt.qt_i18n import get_anc_level_names
from openfreebuds_qt.utils import OfbCoreEvent, blocked_signals, get_img_colored


class OfbQtDeviceControlViewHelper:
    def __init__(self, ctx: IOfbQtApplication, ui: Ui_OfbMainWindowDesign):
        self.ui = ui
        self.ctx = ctx
        self.ofb = ctx.ofb
        self._task: Optional[asyncio.Task] = None

        self.anc_level_option_names = get_anc_level_names()
        self.spatial_effect_names = {
            "default": QApplication.translate("OfbQtDeviceControlViewHelper", "Default"),
            "theater": QApplication.translate("OfbQtDeviceControlViewHelper", "Theater"),
            "cinema": QApplication.translate("OfbQtDeviceControlViewHelper", "Movie theater"),
            "concert_hall": QApplication.translate("OfbQtDeviceControlViewHelper", "Concert hall"),
        }
        
        text_color = ctx.palette().text().color().getRgb()
        icon_batt_l = get_img_colored("batt_l", text_color, "icon/main_window", (16, 16))
        icon_batt_r = get_img_colored("batt_r", text_color, "icon/main_window", (16, 16))
        icon_batt_c = get_img_colored("batt_c", text_color, "icon/main_window", (16, 16))

        self.ui.anc_awr.setIcon(QIcon(get_img_colored("anc_awr", text_color, "icon/main_window")))
        self.ui.anc_off.setIcon(QIcon(get_img_colored("anc_off", text_color, "icon/main_window")))
        self.ui.anc_on.setIcon(QIcon(get_img_colored("anc_on", text_color, "icon/main_window")))
        self.ui.spatial_off.setIcon(QIcon(get_img_colored("spatial_off", text_color, "icon/main_window")))
        self.ui.spatial_fixed.setIcon(QIcon(get_img_colored("spatial_fixed", text_color, "icon/main_window")))
        self.ui.spatial_head.setIcon(QIcon(get_img_colored("spatial_head", text_color, "icon/main_window")))

        self.ui.batt_l_icon.setPixmap(icon_batt_l)
        self.ui.batt_r_icon.setPixmap(icon_batt_r)
        self.ui.batt_c_icon.setPixmap(icon_batt_c)
        self.ui.anc_on.clicked.connect(self.set_anc_on)
        self.ui.anc_off.clicked.connect(self.set_anc_off)
        self.ui.anc_awr.clicked.connect(self.set_anc_awr)
        self.ui.anc_level.currentTextChanged.connect(self.set_anc_level)
        self.ui.spatial_off.clicked.connect(lambda: self.set_spatial_mode("off"))
        self.ui.spatial_fixed.clicked.connect(lambda: self.set_spatial_mode("fixed"))
        self.ui.spatial_head.clicked.connect(lambda: self.set_spatial_mode("head_tracking"))
        self.ui.spatial_effect.currentTextChanged.connect(self.set_spatial_effect)
        self.ui.spatial_root.setVisible(False)
        self.ui.spatial_effect.setVisible(False)
        self.ui.control_root.setVisible(False)

    def set_anc_level(self, value):
        code = reverse_dict(self.anc_level_option_names).get(value)
        self._task = asyncio.create_task(
            self.ofb.set_property("anc", "level", code)
        )

    def set_anc_off(self):
        self._task = asyncio.create_task(
            self.ofb.set_property("anc", "mode", "normal")
        )

    def set_anc_on(self):
        self._task = asyncio.create_task(
            self.ofb.set_property("anc", "mode", "cancellation")
        )

    def set_anc_awr(self):
        self._task = asyncio.create_task(
            self.ofb.set_property("anc", "mode", "awareness")
        )

    def set_spatial_mode(self, mode: str):
        self._task = asyncio.create_task(
            self.ofb.set_property("sound", "spatial_audio_mode", mode)
        )

    def set_spatial_effect(self, value: str):
        code = reverse_dict(self.spatial_effect_names).get(value)
        if code is not None:
            self._task = asyncio.create_task(
                self.ofb.set_property("sound", "spatial_audio_effect", code)
            )

    async def update_ui(self, event: OfbCoreEvent):
        force_render = False

        if event.kind_match(OfbEventKind.STATE_CHANGED):
            state = await self.ofb.get_state()
            visible = state == IOpenFreebuds.STATE_CONNECTED
            self.ui.control_root.setVisible(visible)
            force_render = True

            title = "OpenFreebuds"
            if visible:
                title, _ = await self.ofb.get_device_tags()
            elif state == IOpenFreebuds.STATE_WAIT:
                title = QApplication.translate("OfbQtDeviceControlViewHelper", "Connecting…")
            self.ui.device_name_view.setText(title)

        if event.is_changed("battery", "") or force_render:
            battery = await self.ofb.get_property("battery")
            if battery is not None:
                await self._update_battery(battery)

        if event.is_changed("anc") or force_render:
            anc = await self.ofb.get_property("anc")
            self.ui.anc_root.setVisible(anc is not None)
            if anc is not None:
                await self._update_anc(anc)
            else:
                self.ui.anc_level.setVisible(False)

        if event.is_changed("sound", "spatial_audio_mode") or event.is_changed("sound", "spatial_audio_effect") or force_render:
            sound = await self.ofb.get_property("sound")
            has_spatial = sound is not None and sound.get("spatial_audio_mode") is not None
            self.ui.spatial_root.setVisible(has_spatial)
            if has_spatial:
                self._update_spatial(sound)
            else:
                self.ui.spatial_effect.setVisible(False)

    async def _update_anc(self, anc: dict):
        mode = anc["mode"]
        self.ui.anc_on.setChecked(mode == "cancellation")
        self.ui.anc_awr.setChecked(mode == "awareness")
        self.ui.anc_off.setChecked(mode == "normal")

        level = anc.get("level", None)
        self.ui.anc_level.setVisible(level is not None)
        if level is not None:
            options = anc["level_options"].split(",")
            with blocked_signals(self.ui.anc_level):
                self.ui.anc_level.clear()
                for opt_code in options:
                    self.ui.anc_level.addItem(self.anc_level_option_names.get(opt_code, str(opt_code)))
                self.ui.anc_level.setCurrentText(self.anc_level_option_names.get(level, str(level)))

    def _update_spatial(self, sound: dict):
        mode = sound.get("spatial_audio_mode")
        options = sound.get("spatial_audio_mode_options", "off,fixed,head_tracking").split(",")
        self.ui.spatial_head.setVisible("head_tracking" in options)
        self.ui.spatial_off.setChecked(mode == "off")
        self.ui.spatial_fixed.setChecked(mode == "fixed")
        self.ui.spatial_head.setChecked(mode == "head_tracking")

        effect = sound.get("spatial_audio_effect")
        effect_opts = sound.get("spatial_audio_effect_options")
        show_effect = mode not in (None, "off") and effect is not None and effect_opts is not None
        self.ui.spatial_effect.setVisible(show_effect)
        if show_effect:
            options = effect_opts.split(",")
            with blocked_signals(self.ui.spatial_effect):
                self.ui.spatial_effect.clear()
                for opt_code in options:
                    self.ui.spatial_effect.addItem(self.spatial_effect_names.get(opt_code, str(opt_code)))
                self.ui.spatial_effect.setCurrentText(self.spatial_effect_names.get(effect, str(effect)))

    async def _update_battery(self, battery: dict):
        is_tws = "case" in battery
        self.ui.batt_l_root.setVisible(is_tws)
        self.ui.batt_r_root.setVisible(is_tws)
        self.ui.batt_l_text.setText(f'{battery.get("left", "--")}%')
        self.ui.batt_r_text.setText(f'{battery.get("right", "--")}%')
        self.ui.batt_c_text.setText(f'{battery.get("case" if is_tws else "global", "--")}%')
