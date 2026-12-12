from openfreebuds.driver.huawei.driver.generic import OfbDriverHuaweiGeneric
from openfreebuds.driver.huawei.handler import *


class OfbDriverHuawei7(OfbDriverHuaweiGeneric):
    """
    HUAWEI FreeBuds 7

    Protocol data referenced from the HuaweiPods-ColorOS FreeBuds 7 adaptation
    notes (product id 000174, code name ZAB1). Commands are the same family as
    FreeBuds 6i / Pro series: ANC 2B04/2B2A, HD audio 2BA2/2BA3, EQ 2B49/2B4A,
    gestures 011F/0120, 0125/0126, 2B1E/2B1F, low latency 2B6C.
    """
    def __init__(self, address):
        super().__init__(address)
        self._spp_service_port = 1
        self.handlers = [
            OfbHuaweiInfoHandler(),
            OfbHuaweiStateInEarHandler(),
            OfbHuaweiBatteryHandler(),
            OfbHuaweiAncHandler(w_cancel_lvl=True, w_cancel_dynamic=True),
            OfbHuaweiActionDoubleTapHandler(w_in_call=True, w_known_only=True, w_linked=True),
            OfbHuaweiActionTripleTapHandler(w_known_only=True),
            OfbHuaweiActionLongTapSplitHandler(w_right=True),
            OfbHuaweiActionSwipeGestureHandler(),
            OfbHuaweiPinchGestureHandler(),
            OfbHuaweiConfigAutoPauseHandler(),
            OfnHuaweiSoundQualityPreferenceHandler(),
            OfbHuaweiLowLatencyPreferenceHandler(),
            OfbHuaweiEqualizerPresetHandler(w_presets={
                5: "default",       # 悦彰均衡
                9: "voices",        # 悦彰人声
                2: "hardbass",      # 悦彰低音
                0xC9: "symphony",   # 悦彰古典
                13: "movie",        # 电影模式
                15: "podcast",      # 播客人声
                14: "game",         # 游戏音效
                16: "sport",        # 运动模式
            }, w_custom=True, w_hide_custom_labels=["Symphony", "Hi-Fi"],
                w_raw_packets={
                    0xC9: bytes.fromhex(
                        "5A001D002B490101C902010A050101030AFB141E0A0000E7F60A000403323031C367"
                    ),
                }),
            OfbHuaweiVoiceLanguageHandler(),
            OfbHuaweiDualConnectHandler(w_auto_connect=False),
        ]
