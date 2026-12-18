from openfreebuds.driver.huawei.driver.generic import OfbDriverHuaweiGeneric
from openfreebuds.driver.huawei.handler import *


class OfbDriverHuaweiPro5(OfbDriverHuaweiGeneric):
    def __init__(self, address):
        super().__init__(address)
        self._spp_service_port = 1
        self.handlers = [
            OfbHuaweiInfoHandler(),
            OfbHuaweiAncHandler(w_cancel_lvl=True, w_cancel_dynamic=True, w_voice_boost=True),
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
            OfbHuaweiActionPinchExtHandler([
                HuaweiPinchSpec("pinch_call_once", 0, 1, {
                    -1: "tap_action_off",
                    0: "tap_action_answer",
                }, shared=True),
                HuaweiPinchSpec("pinch_call_twice", 1, 1, {
                    -1: "tap_action_off",
                    1: "tap_action_reject",
                }, shared=True),
                HuaweiPinchSpec("pinch_hold", 3, 0, {
                    -1: "tap_action_off",
                    5: "tap_action_assistant",
                    6: "tap_action_switch_anc",
                }, w_right=True),
            ]),
            OfbHuaweiLowLatencyPreferenceHandler(),
            OfbHuaweiEqualizerPresetHandler(w_custom=True),
        ]
