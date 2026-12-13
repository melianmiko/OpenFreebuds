from openfreebuds.driver.huawei.driver.generic import OfbDriverHuaweiGeneric
from openfreebuds.driver.huawei.handler import *


class OfbDriverHuaweiEyewear2(OfbDriverHuaweiGeneric):
    """
    HUAWEI Eyewear 2 (00014F / ZCA1 / Lafite)

    Smart glasses without ANC, EQ or charging case. Capability set from the
    official 2.0.7.321 resources:

    - assets/config/config_ZCA1.json: per-side battery without a charging case
      (isSupportBox is false; the temples still answer the two-value battery
      page), findHeadset 1 (unsupported), quiet/noisy environment volume,
      dual-connect menu entry, glasses cleaning card, head-control guidance.
    - assets/touchsetting/config_zca1.json: double tap (left/right/in-call),
      long press (left/right/in-call), swipe.
    - assets/headcontrol/config_zca1.json: nod/shake answer and reject.
    """

    # Official findHeadset value 1 is the same unsupported class as
    # FreeBuds Pro (1st gen) and FreeBuds Studio.
    supports_find_earbud = False

    def __init__(self, address):
        super().__init__(address)
        self._spp_service_port = 1
        self.handlers = [
            OfbHuaweiInfoHandler(),

            # Per-temple levels; no charging case in the official config
            OfbHuaweiBatteryHandler(w_tws=True, w_box=False),

            # Gesture handlers, value sets taken from the official touch config:
            #   double tap  0x011F p1/p2: 1 play/pause, 0 assistant, 255 none
            #   in-call     0x011F p4:    0 answer/end, 255 none
            OfbHuaweiActionDoubleTapHandler(
                w_in_call=True, w_read_in_call=True, w_publish_options=True,
                options_map={
                    1: "tap_action_pause",
                    0: "tap_action_assistant",
                    -1: "tap_action_off",
                },
                options_call_map={
                    0: "tap_action_answer_end",
                    -1: "tap_action_off",
                },
            ),
            # long press 0x2B16 p1/p2: 0 assistant, 15 quick play, 255 none
            # in-call    0x2B16 p4:    0 reject call, 255 none
            OfbHuaweiActionLongTapSplitHandler(
                w_right=True, w_in_call=True, w_anc=False,
                options_map={
                    0: "tap_action_assistant",
                    15: "tap_action_quick_play",
                    -1: "tap_action_off",
                },
                options_call_map={
                    0: "tap_action_reject",
                    -1: "tap_action_off",
                },
            ),
            # swipe 0x2B1E: 0 volume, 1 next/previous song, 255 none
            OfbHuaweiActionSwipeGestureHandler(
                w_both_ears=True,
                options_map={
                    0: "tap_action_change_volume",
                    1: "tap_action_next_prev",
                    -1: "tap_action_off",
                },
            ),

            # Device features
            OfbHuaweiStateInEarHandler(),
            OfbHuaweiDualConnectHandler(),
            OfbHuaweiBigVolumeHandler(),
            # Official ZCA1 tag smart_call_volume: read 0x2B23, write 0x2B22
            OfbHuaweiSmartCallVolumeHandler(),
            OfbHuaweiHeadControlHandler(),

            # Cervical health is not mounted: the glasses echo the 0x2B77 switch
            # query but never emit posture frames (0 frames in testing), so the
            # feature stays dormant. OfbHuaweiCervicalHealthHandler is kept in the
            # tree as a probe for future protocol work.

            # Not supported by Eyewear 2 (absent from the official config):
            # ANC, equalizer, spatial audio, box tone, tone upload, auto pause,
            # adaptive volume, smart charge, wear-based left/right auto switch.
        ]
