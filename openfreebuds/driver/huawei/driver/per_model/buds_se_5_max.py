from openfreebuds.driver.huawei.driver.generic import OfbDriverHuaweiGeneric
from openfreebuds.driver.huawei.handler import *


class OfbDriverHuaweiSe5Max(OfbDriverHuaweiGeneric):
    """
    HUAWEI FreeBuds SE 5 MAX

    Verified on hardware: model BTFT0026K, submodel BTFT0026-00017D,
    hardware Cyw8c, firmware 1.9.0.239. Uses the standard Huawei SPP command
    family (port 1): battery 0108/0127, ANC 2B04/2B2A, HD audio 2BA2/2BA3,
    EQ 2B49/2B4A (4 built-in presets only), gestures 011F/0120, 0125/0126,
    2B16/2B17, low latency 2B6C, dual connect 2B2E/2B2F.
    """
    def __init__(self, address):
        super().__init__(address)
        self._spp_service_port = 1
        self.handlers = [
            OfbHuaweiLogsHandler(),
            OfbHuaweiInfoHandler(),
            OfbHuaweiStateInEarHandler(),
            OfbHuaweiBatteryHandler(),
            OfbHuaweiAncHandler(w_cancel_lvl=True, w_cancel_dynamic=True),
            OfbHuaweiActionDoubleTapHandler(w_in_call=True),
            OfbHuaweiActionTripleTapHandler(),
            OfbHuaweiActionLongTapSplitHandler(w_right=True, w_extra_options=True),
            OfnHuaweiSoundQualityPreferenceHandler(),
            OfbHuaweiEqualizerPresetHandler(w_presets={
                1: "default",
                2: "hardbass",
                3: "treble",
                9: "voices",
            }),
            OfbHuaweiLowLatencyPreferenceHandler(),
            OfbHuaweiDualConnectHandler(w_auto_connect=False),
        ]
