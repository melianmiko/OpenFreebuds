from typing import Optional

from PyQt6.QtWidgets import QMessageBox, QWidget

from openfreebuds.exceptions import OfbError
from openfreebuds.utils.stupid_rpc import RemoteError
from openfreebuds_qt.utils.core_event import OfbCoreEvent
from openfreebuds_qt.utils.qt_utils import exec_msg_box_async
from openfreebuds_qt.app.widget import OfbQListItem
from openfreebuds_qt.generic import IOfbQtApplication


class OfbQtCommonModule(QWidget):
    def __init__(self, parent: QWidget, context: IOfbQtApplication):
        super().__init__(parent)
        self.ctx = context
        self.ofb = context.ofb
        self.list_item: Optional[OfbQListItem] = None

    async def update_ui(self, event: OfbCoreEvent):
        pass

    async def set_device_property(self, group: str, prop: str, value: str):
        """Restore the controls if a device rejects a change or stops responding."""
        try:
            await self.ofb.set_property(group, prop, value)
        except (OfbError, OSError, RemoteError) as error:
            await self.update_ui(OfbCoreEvent(None))
            message = str(error.args[0]) if error.args else self.tr("Request timed out")
            await exec_msg_box_async(QMessageBox(QMessageBox.Icon.Warning, self.tr("Failed"), message, parent=self))
