from contextlib import suppress

from PyQt6.QtWidgets import QMessageBox, QWidget
from qasync import asyncSlot

from openfreebuds.exceptions import OfbError
from openfreebuds.utils.logger import create_logger
from openfreebuds.utils.stupid_rpc import RemoteError
from openfreebuds_qt.generic import IOfbQtApplication
from openfreebuds_qt.qt_i18n import get_eq_preset_names
from openfreebuds_qt.tray.menu_generic import OfbQtTrayMenuCommon
from openfreebuds_qt.utils.qt_utils import exec_msg_box_async


log = create_logger("OfbDeviceEqualizerTrayMenu")


class OfbDeviceEqualizerTrayMenu(OfbQtTrayMenuCommon):
    def __init__(self, parent: QWidget, ctx: IOfbQtApplication):
        super().__init__(parent, ctx.ofb)
        self.ctx = ctx

        self.setTitle(self.tr("Equalizer preset…"))
        self.eq_preset_names = get_eq_preset_names()

    async def update_ui(self):
        current = await self.ofb.get_property("sound", "equalizer_preset")
        options = await self.ofb.get_property("sound", "equalizer_preset_options")
        if options is None:
            return

        self.clear()
        for code in options.split(","):
            self._add_item(code, self.eq_preset_names.get(code, code), code == current)

    def _add_item(self, code: str, display_name: str, active: bool = False):
        @asyncSlot()
        async def set_mode(_):
            try:
                await self.ofb.set_property("sound", "equalizer_preset", code)
            except (OfbError, OSError, RemoteError) as error:
                log.warning("Could not change equalizer preset: %s", error)
                if item in self.actions():
                    item.setChecked(active)
                with suppress(OfbError, OSError, RemoteError):
                    await self.update_ui()
                dialog = QMessageBox(
                    QMessageBox.Icon.Warning, self.title(),
                    self.tr("Could not confirm the equalizer preset on the earbuds."),
                    QMessageBox.StandardButton.Ok, self.ctx.main_window,
                )
                try:
                    await exec_msg_box_async(dialog)
                finally:
                    dialog.deleteLater()
            else:
                await self.update_ui()

        item = self.add_item(text=display_name,
                             callback=set_mode,
                             visible=True,
                             checked=active)
