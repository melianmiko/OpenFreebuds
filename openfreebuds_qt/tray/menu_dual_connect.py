import json

from PyQt6.QtWidgets import QWidget
from qasync import asyncSlot

from openfreebuds_qt.generic import IOfbQtApplication
from openfreebuds_qt.tray.menu_generic import OfbQtTrayMenuCommon


class OfbDeviceDualConnectTrayMenu(OfbQtTrayMenuCommon):
    def __init__(self, parent: QWidget, ctx: IOfbQtApplication):
        super().__init__(parent, ctx.ofb)

        self.setTitle(self.tr("Dual-connect…"))

    async def update_ui(self):
        devices = await self._get_devices()
        self.clear()
        self._sections[-1].clear()
        for addr, device in devices.items():
            self._add_item(addr, device["name"], device["connected"])

    async def _get_devices(self):
        data = await self.ofb.get_property("dual_connect")
        if not data or data.get("preferred_device") is None or data.get("manage_devices") == "false":
            return {}
        return json.loads(data.get("devices", "{}"))

    def _add_item(self, addr: str, display_name: str, active: bool):
        @asyncSlot(bool)
        async def toggle(_checked: bool):
            if addr not in await self._get_devices():
                return
            await self.ofb.set_property("dual_connect", f"{addr}:connected", json.dumps(not active))
            await self.update_ui()

        self.add_item(text=display_name, callback=toggle, checked=active)
