# HUAWEI FreeBuds SE 5 MAX

Protocol: Huawei SPP, port 1

Verified on real hardware (model `BTFT0026K`, submodel `BTFT0026-00017D`,
hardware `Cyw8c`, firmware `1.9.0.239`) on Linux with PipeWire / WirePlumber.

## Features

- Battery level (left, right, case): ✅ (protocol `0108` / `0127`)
- Control noise cancellation (off / cancellation / awareness): ✅ (`2B04` / `2B2A`)
  - With cancellation level: ✅ (`comfort` / `normal` / `ultra` / `dynamic`)
- Sound quality preference (LDAC): ✅ (`2BA2` / `2BA3`)
- Equalizer presets: ✅ (`2B49` / `2B4A`, 4 built-in presets only: `default`, `hardbass`, `treble`, `voices`)
- Low latency mode: ✅ (`2B6C`)
- Gestures: ✅ double tap with in-call (`011F`/`0120`), triple tap (`0125`/`0126`),
  long press split with extra options (`2B16`/`2B17`)
- Dual connect: ✅ (`2B2E` / `2B2F`, `w_auto_connect=False`)
- In-ear state: ✅
- Voice language / auto-pause: ❓ (not yet verified)

## Notes

- FreeBuds SE 5 MAX only advertises LDAC in its A2DP endpoints after "Prefer sound quality" (`2BA2` = `sqp_quality`) is enabled. Reconnecting Bluetooth once is required for the host to renegotiate and expose LDAC.
- Custom EQ (`w_custom=True`) and fake built-in presets (`w_fake_built_in=True`) must remain disabled: sending a 10-band custom payload (`2B49` with `param_1=0xC9`) causes a response read conflict and `TimeoutError` on firmware `1.9.0.239`.
