"""Find-device page: earbud ring, charging-case ring and case battery from its BLE broadcast."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox, QSizePolicy
from qasync import asyncSlot

from openfreebuds import OfbEventKind
from openfreebuds_qt.app.module.common import OfbQtCommonModule
from openfreebuds_qt.designer.find_device import Ui_OfbQtFindDeviceModule
from openfreebuds_qt.utils.async_dialog import run_dialog_async
from openfreebuds_qt.utils.core_event import OfbCoreEvent
from openfreebuds_qt.utils.qt_utils import qt_error_handler

CASE_LEVEL_MAX = 7


class OfbQtFindDeviceModule(Ui_OfbQtFindDeviceModule, OfbQtCommonModule):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setupUi(self)

        self.find_earbud_root.setVisible(False)
        self.find_box_root.setVisible(False)
        self.box_battery_bar.setRange(0, CASE_LEVEL_MAX)
        self.box_battery_bar.setFormat("%v / %m")

        for button in (self.find_earbud_left, self.find_earbud_right, self.find_earbud_both):
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(120)
        find_layout = self.find_earbud_buttons.layout()
        for index in range(find_layout.count()):
            find_layout.setStretch(index, 1)

        self.find_earbud_left.clicked.connect(lambda: self.on_find_earbud("left"))
        self.find_earbud_right.clicked.connect(lambda: self.on_find_earbud("right"))
        self.find_earbud_both.clicked.connect(lambda: self.on_find_earbud("both"))
        self.box_ring_button.clicked.connect(self.on_box_ring)

    async def update_ui(self, event: OfbCoreEvent):
        async with qt_error_handler("OfbQtFindDeviceModule_UpdateUi", self.ctx):
            if event.kind_match(OfbEventKind.DEVICE_CHANGED):
                earbud_visible = await self.ofb.get_property(
                    "config", "find_earbud_supported") == "true"
                box_available = await self.ofb.get_property(
                    "config", "find_box_available") == "true"
                box_visible = box_available or await self.ofb.get_property(
                    "config", "find_box_supported") == "true"

                self.find_earbud_root.setVisible(earbud_visible)
                self.find_box_root.setVisible(box_visible)
                self.list_item.setVisible(earbud_visible or box_visible)

                await self.refresh_find_state()
                await self.refresh_box_state()

            if event.kind_match(OfbEventKind.DEVICE_CHANGED) \
                    or event.is_changed("state", "find_earbud_ringing"):
                await self.refresh_find_state()

            if event.kind_match(OfbEventKind.DEVICE_CHANGED) \
                    or event.is_changed("state", "find_box_ringing"):
                await self.refresh_box_ring_state()

            if event.kind_match(OfbEventKind.DEVICE_CHANGED) \
                    or event.is_changed("state", "box_present") \
                    or event.is_changed("state", "box_mac") \
                    or event.is_changed("state", "box_battery_level") \
                    or event.is_changed("state", "box_left_in_box") \
                    or event.is_changed("state", "box_right_in_box"):
                await self.refresh_box_state()

    # ---- Earbuds -----------------------------------------------------

    async def refresh_find_state(self):
        ringing = await self.ofb.get_property("state", "find_earbud_ringing") or ""
        sides = [part for part in ringing.split(",") if part]

        self.find_earbud_left.setText(
            self.tr("Stop ringing") if "left" in sides else self.tr("Left earbud ring"))
        self.find_earbud_right.setText(
            self.tr("Stop ringing") if "right" in sides else self.tr("Right earbud ring"))
        self.find_earbud_both.setText(
            self.tr("Stop ringing") if sides else self.tr("Both earbuds ring"))

        if not sides:
            self.find_earbud_status.setText(self.tr("Not ringing"))
        elif "left" in sides and "right" in sides:
            self.find_earbud_status.setText(self.tr("Both earbuds are ringing"))
        elif "left" in sides:
            self.find_earbud_status.setText(self.tr("Left earbud is ringing"))
        else:
            self.find_earbud_status.setText(self.tr("Right earbud is ringing"))

    @asyncSlot()
    async def on_find_earbud(self, side: str):
        async with qt_error_handler("OfbQtFindDeviceModule_FindEarbud", self.ctx):
            ringing = await self.ofb.get_property("state", "find_earbud_ringing") or ""
            sides = [part for part in ringing.split(",") if part]
            active = bool(sides) if side == "both" else side in sides

            if active:
                await self._send_find_command(f"stop:{side}")
                return

            if await self._is_worn(side):
                if not await self._confirm_worn():
                    return

            await self._send_find_command(f"ring:{side}")

    async def _is_worn(self, side: str) -> bool:
        """Whether the ear that will ring is currently worn; fall back to the global in_ear value."""
        def as_bool(value) -> bool | None:
            if value == "true":
                return True
            if value == "false":
                return False
            return None

        left = as_bool(await self.ofb.get_property("battery", "left_in_ear"))
        right = as_bool(await self.ofb.get_property("battery", "right_in_ear"))

        if side == "left":
            if left is not None:
                return left
            return as_bool(await self.ofb.get_property("state", "in_ear")) is True
        if side == "right":
            if right is not None:
                return right
            return as_bool(await self.ofb.get_property("state", "in_ear")) is True
        if left is not None or right is not None:
            return bool(left) or bool(right)
        return as_bool(await self.ofb.get_property("state", "in_ear")) is True

    async def _send_find_command(self, command: str):
        try:
            await self.ofb.set_property("config", "find_earbud", command)
        except Exception:
            self.find_earbud_status.setText(self.tr("Failed"))
            return
        await self.refresh_find_state()

    async def _confirm_worn(self) -> bool:
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setWindowTitle(self.tr("Earbuds are being worn"))
        dialog.setText(self.tr("The earbuds you are about to ring are being worn. "
                               "Loud sound at close range may damage your hearing. Ring anyway?"))
        ring_button = dialog.addButton(self.tr("Ring anyway"), QMessageBox.ButtonRole.AcceptRole)
        cancel_button = dialog.addButton(self.tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        ring_button.clicked.connect(dialog.accept)
        cancel_button.clicked.connect(dialog.reject)
        dialog.setDefaultButton(cancel_button)
        dialog.setEscapeButton(cancel_button)
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        return await run_dialog_async(dialog)

    # ---- Charging case -----------------------------------------------

    async def refresh_box_ring_state(self):
        supported = await self.ofb.get_property(
            "config", "find_box_supported") == "true"
        ringing = await self.ofb.get_property("state", "find_box_ringing") == "true"
        self.box_ring_button.setEnabled(supported)
        if not supported:
            self.box_ring_status.setText(self.tr("Unable to ring the charging case."))
            self.box_ring_button.setText(self.tr("Ring the charging case"))
            return
        self.box_ring_status.setText(
            self.tr("Charging case is ringing") if ringing else self.tr("Not ringing"))
        self.box_ring_button.setText(
            self.tr("Stop ringing") if ringing else self.tr("Ring the charging case"))

    async def refresh_box_state(self):
        present = await self.ofb.get_property("state", "box_present") == "true"
        level = await self.ofb.get_property("state", "box_battery_level") or ""
        mac = await self.ofb.get_property("state", "box_mac") or ""

        self.box_presence_label.setText(
            self.tr("Charging case is nearby") if present
            else self.tr("Charging case is not nearby"))
        self.box_mac_label.setText(
            f'{self.tr("Charging case address")}: {mac}' if mac else "")
        self.box_mac_label.setVisible(bool(mac))
        self.box_battery_row.setVisible(present and level != "")
        if level != "":
            try:
                self.box_battery_bar.setValue(min(max(int(level), 0), CASE_LEVEL_MAX))
            except ValueError:
                pass

        left = await self.ofb.get_property("state", "box_left_in_box")
        right = await self.ofb.get_property("state", "box_right_in_box")
        parts = []
        if left in ("true", "false"):
            parts.append(self.tr("Left earbud: in the case") if left == "true"
                         else self.tr("Left earbud: not in the case"))
        if right in ("true", "false"):
            parts.append(self.tr("Right earbud: in the case") if right == "true"
                         else self.tr("Right earbud: not in the case"))
        self.box_in_box_label.setText("  ·  ".join(parts))
        self.box_in_box_label.setVisible(bool(parts))

        await self.refresh_box_ring_state()

    @asyncSlot()
    async def on_box_ring(self):
        async with qt_error_handler("OfbQtFindDeviceModule_BoxRing", self.ctx):
            if await self.ofb.get_property("config", "find_box_supported") != "true":
                await self.refresh_box_ring_state()
                return
            ringing = await self.ofb.get_property("state", "find_box_ringing") == "true"
            self.box_ring_button.setEnabled(False)
            try:
                if ringing:
                    await self.ofb.set_property("config", "find_box", "stop")
                else:
                    self.box_ring_status.setText(self.tr("Connecting to the charging case…"))
                    ok = await self.ofb.set_property("config", "find_box", "ring")
                    if not ok:
                        self.box_ring_status.setText(self.tr("Unable to ring the charging case."))
            finally:
                await self.refresh_box_state()
