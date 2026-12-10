# HONOR Earbuds X10 Pro

Tested on Fedora with firmware `V20.0.0.144` and model ID `SCT-T10C`. OpenFreebuds recognizes the observed Bluetooth name `荣耀Earbuds X10 Pro` and the English alias `HONOR Earbuds X10 Pro`.

## Features

| Feature | Hardware result |
| --- | --- |
| Battery | The earbuds report separate left, right, and case percentages over SPP. OpenFreebuds also receives battery notifications. |
| Device information | The firmware version and model are readable. |
| ANC modes | Off, noise cancellation, and awareness each changed and read back while both earbuds were worn. |
| ANC strength | The four settings that OpenFreebuds calls Normal, Comfort, Ultra, and Dynamic each changed and read back. Those labels come from the existing Huawei driver. |
| In-ear status | OpenFreebuds reads the initial status of both earbuds. The firmware reported each bud as out of the ear before wear and each as in the ear during wear. |
| EQ | **Sound quality** offers Default, Bass-boost, Voices, and Treble-boost. All four values changed and read back on the earbuds. |
| Wear detection | The **Other settings** switch changed and read back in both states. Automatic pausing during playback was not tested. |
| Gestures | The earbuds accepted and reported the left and right double-tap, triple-tap, and long-press assignments, including the in-call double tap and long press. Gesture actions during playback and calls were not tested. |
| Multipoint | The **Dual-connect** panel can change the global switch and read the paired-device list. The playback flag can stay off during direct PipeWire playback. Audio switching between two hosts was not tested. |
| Spatial audio | **Sound quality** can switch spatial audio on and off. The earbuds returned the expected setting, and the separate spatial-status query confirmed that it turned on. Its audible effect was not tested. |
| Awareness mode | **Sound quality** can select Ambient mode or Voice boost. Both settings read back; their audible effect was not tested. |
| Find earbuds | **Other settings** can ring and stop either connected bud. The owner heard the rings, and the earbuds reported the matching start and stop states for each side. Starting requires the selected bud to report that it is out of the ear. |

The earbuds can reject ANC changes when either bud reports that it is out of the ear. The driver checks the reply and reads the mode back after each write. To re-enter cancellation, it sends the last reported cancellation level. If the earbuds haven't reported one, it uses Dynamic.

## Unmapped settings

OpenFreebuds does not edit the long-press ANC cycle or offer a prompt-language switch for this model. The tested earbuds kept playing Chinese ANC prompts after accepting British English language requests.

The HONOR profile provides four EQ presets and no custom EQ bands.

## Bluetooth transport

The driver uses Huawei MBB frames over the standard Serial Port service, UUID `00001101-0000-1000-8000-00805f9b34fb`, on RFCOMM channel 1.

The settings use commands `01 3A` (read) and `01 39` (write). Their indices and values come from HONOR's [T19C service map](https://contentplatform-drcn.hihonorcdn.com/HCEPBusiness/T19C/en/service_text.json).
