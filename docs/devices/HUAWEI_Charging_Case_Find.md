# HUAWEI charging case: near-field find

Applies to models whose charging case exposes the `0xFDEE` find broadcast and a
BLE command service: FreeBuds 6, FreeBuds 7, FreeBuds Pro 3 / 4 / 5, FreeClip 1 /
2 / 2 S. The handler is mounted next to the case-tone handler, and is enabled only
when the earbuds return a 16-byte salt.

## Why it is a separate link

The case does not relay find commands through the earbuds. It advertises as its
own BLE peripheral and accepts a GATT connection:

| Item | Value |
|---|---|
| Service | `ed435019-376d-484f-9c10-2b1d3876c58e` |
| TX (write) | `1bba0371-41e6-4798-803d-34630bb3073d` |
| RX (notify) | `1bba0372-41e6-4798-803d-34630bb3073e` |
| CCCD | `00002902-0000-1000-8000-00805f9b34fb` |
| Broadcast service data | `0xFDEE` |

Frames are byte-identical to SPP: `5A | LEN(2 bytes, big-endian) | 00 | body |
CRC16`, so `HuaweiSppPackage` is reused unchanged.

## Discovery

### Forward lookup: case MAC from the earbuds

The earbuds know which case they were paired with. Device-info `0x0107`
parameter **27 (0x1B)** returns the case MAC as six raw bytes:

```
request  01 07 01 1b 00
response 01 07 1b 06 82 e6 1b 79 e5 c0
                    ^^ little-endian, reverse to C0:E5:79:1B:E6:82
```

The bytes are **least-significant first**; the official helper (`utils/m.h`)
reverses all six before formatting. Parameter 32 uses the same order for the
earbud MAC. This is the normal path: the handler reads param 27 during init,
stores it as `state.box_mac`, and connects to that address directly, so the case
can be rung even when its broadcast was missed.

Official mapping (APK 2.0.7.390): `mbb/j` (`DeviceInfoBean.boxMac`), filled by
`mbb/f$h.onParseDeviceInfo` for enum `TYPE1B` (type 27); the response TLV walker
is `utils/q0.w`.

Other MAC-shaped params in the same response (FreeClip 2, little-endian):

| Param | Meaning | Example raw | Formatted |
|---|---|---|---|
| 27 | Charging-case Bluetooth address | `82 e6 1b 79 e5 c0` | `C0:E5:79:1B:E6:82` |
| 29 | NearLink address 1 (likely left) | `b8 cd 64 34 01 00` | `00:01:34:64:CD:B8` |
| 30 | NearLink address 2 (likely right) | `4c 18 65 34 01 00` | `00:01:34:65:18:4C` |
| 32 | Earbud Bluetooth address (the connected one) | `95 6c 45 79 e5 c0` | `C0:E5:79:45:6C:95` |
| 33 | Unknown one-byte flag (always `01` so far) | `01` | `01` |
| 34 | Peer earbud Bluetooth address | `e1 91 45 79 e5 c0` | `C0:E5:79:45:91:E1` |

The official app only parses 27 into `DeviceInfoBean.boxMac`; its device-info
page shows the current Bluetooth address and the case MAC. Params 29/30/32/34
stay in the raw response and are not exposed by the official UI. The 29/30
prefix `00:01:34:...` is distinct from the `C0:E5:79:...` Bluetooth addresses,
which matches NearLink's separate address domain.

### Reverse lookup: case broadcast

The `0xFDEE` service data carries a small TLV list:

```
00 14 00 | 01 06 <paired earbud MAC> | 02 01 <flags>
```

- tag 1 is the only reliable pairing key. Compare it with the connected
  `driver.device_address`; never connect to a case with another MAC.
- tag 2 flags: bit 4 = left earbud in the case, bit 5 = right earbud in the case,
  `(flags & 0x0E) >> 1` = coarse case battery step (0-7).

`00 14` is an intentionally malformed first TLV (tag 0, length 20) that the
official parser skips byte by byte; the parser in `box_find.py` reproduces that.

The case uses the same string MAC as its laser engraving, but with a random
address type. Bleak sees the normal `C0:E5:79:...` string. Its GAP name is
`Keyboard6x` with HID-keyboard appearance `0x03C1` (iOS background keep-alive),
while the advertised local name is `盒子`.

## Authentication

Before any business command the case must answer a challenge. The salt is not
derived from the case; the earbuds return it over the current SPP session:

```
request  2b b4 01 01 31 05 00
response 2b b4 01 01 31 05 10 <salt16>
```

The case challenge is:

```
2b b4 01 01 31 06 20 <rand16> <derived16>
derived = 10-round HMAC-SHA256 chain over (salt || 00000001), XOR-accumulated, first 16 bytes
```

`rand16` is regenerated for every attempt; up to three attempts are made. The
reply is `... 31 07 01` on success. Without authentication, writes are accepted
silently but never answered, so a missing reply cannot be interpreted as
"unsupported".

Measured vector:

```
salt    = 4b07dc2ae16d52ed44e2648a4f4c90b1
rand    = 53c49716c2d2016dd5fd6aa92571ff29
derived = 3bb72928920d5d8007d9cf9563c9e8b0
```

## Commands

```
ring case  2b 5d 01 02 03 00
stop case  2b 5d 01 02 03 01
query      2b 5e 01 01 03
state      2b 5e 01 01 03 02 02 03 <0 ring | 1 idle>
```

`0x2B5D` also returns an ACK (`... 02 02 03 00`); the ACK is a result code, not
a state. Only `0x2B5E` is used for the ringing state. The case pushes state
changes and the ACK without polling.

## Runtime behaviour

- Read device-info param 27 once during handler init. If present, use it as the
  preferred BLE address; if a connection to it fails, scan once and retry the
  advertised address.
- Fetch the salt with up to three `0x2BB4` attempts. Replies whose tag 1 is not
  `0x31` belong to a box-tone feature query and are ignored rather than disabling
  the whole find feature. The Find page shows the case section as soon as the
  handler is mounted; if the salt never arrives, the ring button stays disabled
  and the status explains why.
- Scan for `0xFDEE` every 20 s with a 3 s window while the driver is connected;
  pause while the case link is open. Scanning now supplies battery/in-case state
  and acts as a fallback when param 27 is absent. Three consecutive misses mark
  the case as not nearby and clear the displayed battery.
- Connect lazily only when the user rings; keep the link while ringing and send a
  stop frame before disconnecting. Auto-stop after 60 s, matching the earbud
  guard.
- The case accepts one central at a time. If a phone or the official app holds
  the link, connection fails and the GUI reports it.
- The broadcast battery is an 8-step level, not a percentage. The GUI shows
  `level / 7` and never fabricates a percentage.

## Platform notes

- Windows uses bleak's WinRT backend. Do not use WinRT `StreamSocket` for
  RFCOMM: it collides with the SPP port (`10048`).
- 45-byte writes work on Windows with `response=True`; BlueZ may need
  `response=False` or MTU-sized fragmentation.
- The salt must come from OpenFreebuds' own SPP session; a second RFCOMM client
  cannot connect while the app holds the earbuds.
- The case BLE link is power-hungry and blocks its own broadcast, hence the lazy
  connect / disconnect policy.

Verified on FreeClip 2 + `C0:E5:79:1B:E6:82` (Windows, bleak 3.1). Other models
are mounted by capability but not hardware-tested.
