# HUAWEI FreeBuds SE 4 ANC

Protocol: Huawei SPP, port 1

Checked on firmware 1.9.0.199 (model BTFT0026).

## Features

- Fetch device information and battery level: ✅
- Control noise cancellation: ✅
  - With cancellation level (comfort, normal, ultra)
  - With dynamic cancellation
  - With voice boost in awareness mode: ❓ (untested)
- Set double-tap action: ✅
  - With in-call option
  - No "off" option on this model
- Set triple-tap action: ✅
- Set long-tap action: ✅
  - Split configuration store, with assistant and volume up/down options
  - The noise control cycle is a single setting for both earbuds
- Equalizer: ✅
  - 4 built-in presets
  - Custom presets in-device memory
- Low-latency mode: ✅
- Change voice language: ❓ (current language reads fine, changing is untested)

Not available on this model: swipe gestures, in-ear detection, auto-pause, dual connect.

## Not implemented yet

- In-call long-tap action: `2b16`, param 4. The device accepts it, but the profile doesn't set `w_in_call`
- Per-earbud "in case" state: `0127`/`0108`, param 5 (see #159)

## Not planned features

- Firmware update
