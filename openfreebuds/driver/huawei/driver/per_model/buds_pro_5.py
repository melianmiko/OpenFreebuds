from openfreebuds.driver.huawei.driver.generic import OfbDriverHuaweiGeneric
from openfreebuds.driver.huawei.handler import *


class OfbDriverHuaweiPro5(OfbDriverHuaweiGeneric):
    def __init__(self, address):
        super().__init__(address)
        self._spp_service_port = 1
        self.handlers = [
            OfbHuaweiInfoHandler(),
            OfbHuaweiAncHandler(
                w_cancel_lvl=True,
                w_cancel_dynamic=True,
                w_voice_boost=True,
                w_awareness_adaptive=True,
            ),
            OfbHuaweiBatteryHandler(),
            OfnHuaweiSoundQualityPreferenceHandler(),
            OfbHuaweiEqualizerPresetHandler(w_presets={
                5: "default",
                1: "hardbass",
                2: "treble",
                9: "voice",
            }),
            OfbHuaweiConfigAutoPauseHandler(),
            OfbHuaweiDualConnectHandler(),
            OfbHuaweiStateInEarHandler(),
            OfbHuaweiVoiceLanguageHandler(),
            OfbHuaweiActionDoubleTapHandler(
                w_in_call=True,
                w_known_only=True,
                w_linked=True,
                options_map={-1: "tap_action_off", 1: "tap_action_pause"},
            ),
            OfbHuaweiActionTripleTapHandler(w_known_only=True),
            OfbHuaweiActionLongTapSplitHandler(w_right=True, w_assistant=True),
            OfbHuaweiActionSwipeGestureHandler(),
            OfbHuaweiPinchGestureHandler(),
            OfbHuaweiLowLatencyPreferenceHandler(),
            OfbHuaweiEqualizerPresetHandler(w_custom=True),
        ]
