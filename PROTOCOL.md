# Montech HyperFlow Digital 360 — HID Protocol

Reverse-engineered protocol notes for the LCD module on the Montech HyperFlow
Digital 360. May also apply to the 240 model (untested).

## Device

- **USB VID:PID:** `1a2c:4e85`
- **Manufacturer string:** `SEMICO`
- **Product string:** `USB Gaming Keyboard` (yes, really — it's a SEMICO HID
  controller and Montech didn't change the descriptor)
- **Interfaces:** 2
  - Interface 0: HID keyboard (decoy / reused descriptor)
  - **Interface 1: Vendor-defined HID, Usage Page `0xFF01`** ← LCD control

## HID Report Descriptor (Interface 1)
06 01 FF       Usage Page (Vendor 0xFF01)
09 01          Usage 0x01
A1 01          Collection (Application)
85 07            Report ID 7
09 03            Usage 0x03
15 00            Logical Min 0
26 FF 00         Logical Max 255
75 08            Report Size 8
95 3F            Report Count 63
B1 02            Feature, 63 bytes
09 04            Usage 0x04
75 08            Report Size 8
95 3F            Report Count 63
91 02            Output, 63 bytes
C0             End Collection
So Report ID 7 has both a 63-byte Output report and a 63-byte Feature report.
**Either works to drive the display.** The Windows software uses Feature
(`HidD_SetFeature` / `SET_REPORT` control transfer); writing to `/dev/hidraw*`
sends an Output report. Both produce identical results on this device.

## Packet Format

64 bytes total: `[Report ID 0x07] [63 bytes payload]`

| Offset | Field | Notes |
|--------|-------|-------|
| 0 | Report ID | Always `0x07` |
| 1 | Hundreds digit | `0–9` lights the corresponding 7-seg digit; `0xFF` (or any value > 9) leaves the digit blank. Sending `0` *displays* "0", which looks ugly for low temps — use `0xFF` to hide the leading zero. |
| 2 | Tens digit | `0–9`; same as above |
| 3 | Ones digit | `0–9`; same as above |
| 4 | Bar graph + unit flag | high nibble = bar segments (0–10 valid; 11–15 turn the bar off entirely); bit 0 = unit (`0` = °C, `1` = °F); other bits seem to have no effect |
| 5 | Source | `0x00` = CPU label; non-zero = GPU label |
| 6–62 | Reserved | Always `0x00` |

### Bar Graph

The bar graph has **10 functional segments**, with hardware-controlled color
that increases in intensity:

| Segments | Color |
|----------|-------|
| 1–4 | Orange |
| 5–7 | Red |
| 8–10 | Dark red |

The high nibble of byte 4 directly encodes the segment count. Values 11–15
(`0xB0–0xF0`) result in the bar showing **zero** segments, suggesting the
firmware treats them as "invalid".

Marketing images show a 12-segment bar; the actual hardware in tested units
has 10.

### Watchdog

The firmware appears to require packets at least every ~1 second; otherwise
the LCD blanks. Push at 0.3–0.5 s for a stable display. The official Windows
driver pushes at 1 Hz, which sometimes causes brief flicker (a known minor
issue).

## Examples

| Display | Packet (after Report ID 0x07) |
|---------|-------------------------------|
| `CPU 42 °C`, 3-segment bar | `FF 04 02 30 00` |
| `GPU 78 °F`, 8-segment bar | `FF 07 08 81 01` |
| `CPU 100 °C`, 10-segment bar | `01 00 00 A0 00` |
| All off | `00 00 00 00 00` |
| `CPU --- °C`, no bar | `FF FF FF 00 00` |

(`0x81` = `(8 << 4) | 0x01` = 8 segments + °F flag)

## Reverse-Engineering Method

1. Confirmed VID:PID via `lsusb` and the device's HID report descriptor
2. Verified `/dev/hidrawN` permissions and udev rules
3. Installed the official Windows software via Wine
4. Captured USB traffic of the Windows software using `usbmon`:
```bash
   sudo modprobe usbmon
   sudo cat /sys/kernel/debug/usb/usbmon/3u > /tmp/log
```
5. Discovered the Windows software issues `SET_REPORT (Feature, ID 7)` control
   transfers, but never with non-zero digit bytes — because Wine doesn't
   provide HWiNFO shared memory, the Windows software couldn't read the
   actual temperature
6. Confirmed packet structure by directly writing crafted packets to
   `/dev/hidrawN` and observing the LCD response
7. Fuzzed each byte / nibble independently to map every visible LCD element
   to its controlling bits

## Things Still Unknown

- **RGB ring lighting:** No combination of bytes produced any reaction from
  the ring on the test unit. Either:
  - The firmware revision tested doesn't implement it (likely — the official
    Windows software has no RGB controls either, just ON/OFF, CPU/GPU, °C/°F)
  - It uses a separate USB endpoint or interface we haven't found
  - It's hardware-driven (e.g. a separate ARGB cable on the cooler)
- **CPU + GPU labels lit simultaneously:** Marketing images show both lit at
  once. We could only light one at a time. May be a render mockup, not a real
  state.
- **Brightness control:** Unknown; possibly Feature-report only.
