# HUAWEI FreeBuds 7

Protocol: Huawei SPP, port 1

Uses the same command family as FreeBuds 6i and the Pro series. Command set
cross-checked against the HuaweiPods-ColorOS FreeBuds 7 adaptation notes
(product id `000174`, code name ZAB1).

## Features

- Battery level (left, right, case): ✅ (protocol `0108` / `0127`)
- Control noise cancellation (off / cancellation / awareness): ✅ (`2B04` / `2B2A`)
  - With cancellation level: ✅ (light / balanced / dynamic; no deep level on this model)
- Sound quality preference (LDAC): ✅ (`2BA2` / `2BA3`)
- Equalizer presets: ✅ (`2B49` / `2B4A`)
- Low latency mode: ✅ (`2B6C`)
- Gestures: double tap (`011F`/`0120`), triple tap (`0125`/`0126`),
  swipe (`2B1E`/`2B1F`), long press split (`2B16`/`2B17`),
  pinch toggles (play/pause, next, previous; write `2B92`, verified
  against Huawei AI Life captures)
- Dual connect: ✅ (`2B2E` / `2B2F`)
- In-ear detection / auto pause: ❓ (protocol present, not yet verified on Windows)
- Spatial audio: not modeled

> Feature list reflects protocol compatibility with the FreeBuds 6i driver
> layout. Except for the sound quality preference frame, hardware verification
> on FreeBuds 7 is still pending.

## Notes

- FreeBuds 7 only announces LDAC in the A2DP SDP record after "prefer sound
  quality" is enabled (`2BA2`), which is what the sound quality preference
  setting in OpenFreebuds does.
- Windows may keep an old SDP cache: if `Alternative A2DP Driver` still shows
  LDAC greyed out after enabling the option, re-pair the earbuds.
