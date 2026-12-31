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
            OfbHuaweiSpatialAudioHandler(),
            OfbHuaweiEqualizerPresetHandler(w_presets={
                18: "tchaikovsky_balance",
                19: "tchaikovsky_concert",
                5: "default",
                9: "voices",
                2: "hardbass",
                0xC9: "symphony",
                13: "movie",
                15: "podcast",
                14: "game",
                16: "sport",
                17: "adaptive_eq",
            }, w_custom=True, w_hide_custom_labels=["Symphony"], w_raw_packets={
                0xC9: bytes.fromhex(
                    "5A001D002B490101C902010A050101030AFB141E0A0000E7F60A000403323031C367"
                ),
            }),
            OfbHuaweiConfigAutoPauseHandler(),
            OfbHuaweiFeatureSwitchHandler({
                "adaptive_audio": 2,
                "alone_noise": 5,
                "conversation_awareness": 27,
            }),
            OfbHuaweiDualConnectHandler(),
            OfbHuaweiStateInEarHandler(w_read=True, w_in_case=True),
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
            OfbHuaweiFindEarbudsHandler(),
        ]
