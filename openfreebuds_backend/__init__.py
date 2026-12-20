import platform

from openfreebuds_backend.dummy import *
from openfreebuds_backend.universal import *

if platform.system() == "Linux":
    from openfreebuds_backend.linux.bluez_io import *
    from openfreebuds_backend.linux.linux_misc import *
    from openfreebuds_backend.linux.dbus.media_control import *
elif platform.system() == "Windows":
    from openfreebuds_backend.windows.bt_win32 import *
    from openfreebuds_backend.windows.ui_win32 import *
    from openfreebuds_backend.windows.misc_win32 import *
    from openfreebuds_backend.windows.media_win32 import *
elif platform.system() == "Darwin":
    from openfreebuds_backend.darwin.bt_macos import *
    from openfreebuds_backend.darwin.misc_macos import *
    from openfreebuds_backend.darwin.rfcomm_transport import *
