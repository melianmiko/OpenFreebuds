# HUAWEI Eyewear 2

Models: `00014F` (`ZCA1` / `Lafite`), sub-models `00` Black, `0A` Sun style, `0B` Round frame.

Protocol: Huawei SPP, port 1

## Features

- Fetch device information and battery level: ✅
  - Per-temple levels, no charging case (official `isSupportBox=false`; the firmware still answers the two-value side page and pads the missing case byte with zero, which is dropped)
- Double-tap gesture: ✅
  - Outside a call: play/pause, wake voice assistant, none
  - In a call: answer/end call, none
- Long-press gesture (separate for left and right temple): ✅
  - Outside a call: wake voice assistant, quick play, none
  - In a call: reject call, none
- Swipe gesture (separate for left and right temple): ✅
  - Change volume, next/previous track, none
  - Writes both temples in one packet, as the official app does
- Head control (nod to answer, shake to reject): ✅
- Dual (multipoint) connection: ✅
- Media volume boost in noisy environments: ✅
- Wearing state: ✅
- Find earbuds: ❌ — official config sets `findHeadset=1`, same class as FreeBuds Pro (1st gen) and FreeBuds Studio

## Not supported by the device

Noise cancellation, equalizer, spatial audio, auto-pause, charging case, case tones and tone upload are not declared in the official `config_ZCA1.json`, so no handler is mounted for them.

## Not modeled yet

- Smart call volume (`smart_call_volume`)
- Volume sync with the phone (`sync_volume`)
- Temple light effect (`light_setting`)
- Periodic lens-cleaning reminder — the official app schedules it on the phone every 14 days rather than receiving a device event

## Notes

- Gesture values come from `assets/touchsetting/config_zca1.json`, head control from `assets/headcontrol/config_zca1.json`, capabilities from `assets/config/config_ZCA1.json` and `assets/feature_config.json` of HUAWEI AI Life 2.0.7.321.
- The swipe write packet (`2b 1e 01 01 <left> 02 01 <right>`) was reconstructed from `Lcom/huawei/audiodevicekit/audiobluetooth/layer/data/mbb/d;->u4`; it has not been verified on hardware yet.
