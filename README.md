# Montech HyperFlow Digital 360 — Linux Driver

Unofficial userspace driver for the **Montech HyperFlow Digital 360** AIO liquid
cooler's LCD display on Linux. The official software is Windows-only; this
project is the result of reverse-engineering the HID protocol so the LCD works
on Ubuntu and other distributions.

![status](https://img.shields.io/badge/status-working-brightgreen)
![platform](https://img.shields.io/badge/platform-Linux-blue)

## Features

- ✅ Live CPU / GPU temperature on the LCD (3-digit, 0–199)
- ✅ CPU / GPU source label
- ✅ °C / °F unit (with automatic conversion)
- ✅ Bar graph (0–10 segments, auto color: orange → red → dark red)
- ✅ Auto-detects AMD and Intel sensors via `hwmon`
- ✅ systemd service for auto-start on boot
- ❌ RGB ring lighting — appears unsupported by this firmware revision
  (no fuzzing pattern lit the ring; see [PROTOCOL.md](PROTOCOL.md))

## Hardware

- **Device:** Montech HyperFlow Digital 360 (and likely Digital 240)
- **USB ID:** `1a2c:4e85` (declared as `SEMICO USB Gaming Keyboard` —
  it's a generic SEMICO HID controller; the cooler does not advertise itself
  as a Montech device)
- **Tested on:** Ubuntu 24.04, AMD Ryzen 9 9950X + ASUS ProArt X870E

## Quick Install

```bash
git clone https://github.com/LinHsiangLung/montech-hyperflow-digital-linux.git
cd montech-hyperflow-digital-linux
sudo ./install.sh
```

That's it — the LCD should start showing your CPU temperature within a few
seconds, and the service will start on every boot.

## Manual Install

```bash
# 1. udev rule (so non-root can access the device)
sudo cp 99-montech.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger

# 2. Replug the cooler's USB cable (or reboot) so the rule applies

# 3. Daemon
mkdir -p ~/montech
cp montechd.py ~/montech/
chmod +x ~/montech/montechd.py

# 4. Try it manually first
python3 ~/montech/montechd.py
# Ctrl+C to stop. The LCD should display your CPU temperature.

# 5. systemd service
sed "s|__USER__|$USER|g; s|__HOME__|$HOME|g" montechd.service \
    | sudo tee /etc/systemd/system/montechd.service
sudo systemctl daemon-reload
sudo systemctl enable --now montechd
```

## Configuration

Set environment variables in `/etc/systemd/system/montechd.service.d/override.conf`
via `sudo systemctl edit montechd`:

| Variable | Default | Values |
|----------|---------|--------|
| `MONTECH_SOURCE` | `cpu` | `cpu` / `gpu` |
| `MONTECH_UNIT` | `c` | `c` / `f` |
| `MONTECH_INTERVAL` | `0.5` | seconds between refreshes |
| `MONTECH_BAR_MIN` | `30` | °C at which the bar graph is empty |
| `MONTECH_BAR_MAX` | `90` | °C at which the bar graph is full |

Example: show GPU temperature in °F, bar graph from 35–85 °C:

```bash
sudo systemctl edit montechd
```

```ini
[Service]
Environment="MONTECH_SOURCE=gpu"
Environment="MONTECH_UNIT=f"
Environment="MONTECH_BAR_MIN=35"
Environment="MONTECH_BAR_MAX=85"
```

```bash
sudo systemctl restart montechd
```

## How It Works

The cooler exposes a vendor-defined HID interface. The daemon:

1. Reads CPU/GPU temperature from `/sys/class/hwmon/`
2. Encodes it into a 64-byte HID Output Report (Report ID `0x07`)
3. Writes it to `/dev/hidraw*` every 0.5 s

The firmware has a watchdog: if it doesn't receive a packet for ~1 s, the LCD
turns off. So the daemon must keep pushing.

Full protocol details: see [PROTOCOL.md](PROTOCOL.md).

## Troubleshooting

**LCD doesn't light up at all**

```bash
# Check the device is detected
lsusb | grep 1a2c

# Should be among the keyboards (it advertises itself as one):
# Bus 003 Device 004: ID 1a2c:4e85 China Resource Semico Co., Ltd USB Gaming Keyboard
```

**Service won't start**

```bash
sudo systemctl status montechd
journalctl -u montechd -n 50 --no-pager
```

**Permission denied on `/dev/hidraw*`**

The udev rule didn't apply. Replug the cooler's USB cable, or reboot.

**The hidraw number is different on my system**

The driver finds the right device by VID/PID, but the daemon hardcodes
`/dev/hidraw5`. To find yours:

```bash
for h in /sys/class/hidraw/hidraw*; do
  echo "$h: $(cat $h/device/uevent | grep HID_ID)"
done
# Pick the one whose report_descriptor is the smallest (~65 bytes — vendor channel)
wc -c /sys/class/hidraw/hidraw*/device/report_descriptor
```

Edit `HID_DEVICE` at the top of `montechd.py`. (TODO: auto-detect.)

## Limitations

- Hardcoded `/dev/hidraw5` — not portable across systems with other HID devices
- Bar graph color is firmware-controlled, not user-configurable
- RGB ring control unknown (likely unimplemented in firmware)
- No verification: if the Wine/Windows software was running, both would fight
  over the device

## Credits

Reverse-engineered with the help of Claude (Anthropic) by capturing USB traffic
of the Windows software running under Wine + `usbmon`, then fuzzing the HID
report space against a live device.

This software is **not affiliated with or endorsed by Montech**.

## License

MIT — see [LICENSE](LICENSE).
