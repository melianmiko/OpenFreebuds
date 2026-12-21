# HONOR Earbuds X10 Pro

Protocol: Huawei SPP, port 1 (standard Serial Port profile)

Device model: `SCT-T10C`

## Features

- Device information and separate battery levels for the left earbud, right earbud, and case
- In-ear status and wear detection toggle
- Noise control: Off, cancellation (Normal, Comfort, Ultra, Dynamic), and awareness (Normal, Voice boost)
- Spatial audio: Off or Fixed
- Dual-connect: toggle multipoint, list paired devices, disconnect or unpair other devices
- Find earbuds: ring or stop either connected earbud under **Other settings**. Remove the earbud first. The ring is loud.
- EQ presets: Default, Bass-boost, Voices, and Treble-boost
- Double-tap, triple-tap, and long-press assignments. **Preferred modes** sets the long-press cycle for both earbuds.

## Notes

- Tested on Fedora with firmware `V20.0.0.144`. The Bluetooth name was `荣耀Earbuds X10 Pro`. OpenFreebuds also recognizes `HONOR Earbuds X10 Pro`.
- The earbuds can reject ANC changes unless both are worn.
- Use Bluetooth settings to reconnect a device. OpenFreebuds only shows Disconnect and Unpair when the earbuds identify the computer running the app.
- EQ, gestures, spatial audio, awareness and wear detection use HONOR's [T19C property indices](https://contentplatform-drcn.hihonorcdn.com/HCEPBusiness/T19C/en/service_text.json) with commands `01 3A` (read) and `01 39` (write).
