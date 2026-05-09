#!/usr/bin/env python3
"""Montech HyperFlow Digital - 狀態列圖示"""
import gi, subprocess, json, os, signal
from pathlib import Path

gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")
from gi.repository import Gtk, GLib, AyatanaAppIndicator3 as AppIndicator3

CONFIG_DIR  = Path.home() / ".config" / "montech"
CONFIG_FILE = CONFIG_DIR / "config.json"
SERVICE     = "montechd"
GUI_PATH    = str(Path.home() / "montech" / "montech_gui.py")

DEFAULTS = {
    "source": "cpu", "unit": "c", "interval": "0.5",
    "bar_min": "30", "bar_max": "90",
}


def load_config():
    if CONFIG_FILE.exists():
        try:
            return {**DEFAULTS, **json.loads(CONFIG_FILE.read_text())}
        except Exception:
            pass
    return dict(DEFAULTS)


def save_config(cfg):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))


def apply_settings(cfg):
    """快速套用(只改 source/unit,不改 bar 區間)"""
    override_dir = "/etc/systemd/system/montechd.service.d"
    override_file = f"{override_dir}/override.conf"
    content = "[Service]\n"
    for key, env in [("source","MONTECH_SOURCE"),("unit","MONTECH_UNIT"),
                     ("interval","MONTECH_INTERVAL"),
                     ("bar_min","MONTECH_BAR_MIN"),("bar_max","MONTECH_BAR_MAX")]:
        content += f'Environment="{env}={cfg[key]}"\n'
    cmd = f"""mkdir -p {override_dir} && cat > {override_file} << 'EOF'
{content}
EOF
systemctl daemon-reload && systemctl restart {SERVICE}"""
    subprocess.Popen(["pkexec", "bash", "-c", cmd])


def get_temp():
    """讀目前的 CPU 溫度(只給狀態列顯示用)"""
    cfg = load_config()
    paths = {
        "cpu": "/sys/class/hwmon/hwmon1/temp1_input",  # k10temp Tctl
        "gpu": "/sys/class/hwmon/hwmon7/temp1_input",  # amdgpu edge
    }
    p = paths.get(cfg["source"], paths["cpu"])
    try:
        return int(Path(p).read_text().strip()) // 1000
    except Exception:
        return None


def get_service_status():
    r = subprocess.run(["systemctl", "is-active", SERVICE],
                       capture_output=True, text=True)
    return r.stdout.strip()


class MontechTray:
    def __init__(self):
        self.indicator = AppIndicator3.Indicator.new(
            "montech-tray",
            "video-display",
            AppIndicator3.IndicatorCategory.HARDWARE
        )
        self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
        self.indicator.set_label("--°C", "Montech")
        
        self._build_menu()
        GLib.timeout_add_seconds(2, self._update_label)
    
    def _build_menu(self):
        cfg = load_config()
        menu = Gtk.Menu()
        
        # 標題(不可點)
        item_title = Gtk.MenuItem(label="Montech LCD")
        item_title.set_sensitive(False)
        menu.append(item_title)
        menu.append(Gtk.SeparatorMenuItem())
        
        # 來源切換
        item_src = Gtk.MenuItem(label="來源")
        item_src.set_sensitive(False)
        menu.append(item_src)
        
        item_cpu = Gtk.RadioMenuItem(label="  CPU")
        item_cpu.set_active(cfg["source"] == "cpu")
        item_cpu.connect("activate", self._on_source, "cpu")
        menu.append(item_cpu)
        
        item_gpu = Gtk.RadioMenuItem.new_with_label_from_widget(item_cpu, "  GPU")
        item_gpu.set_active(cfg["source"] == "gpu")
        item_gpu.connect("activate", self._on_source, "gpu")
        menu.append(item_gpu)
        
        menu.append(Gtk.SeparatorMenuItem())
        
        # 單位切換
        item_unit = Gtk.MenuItem(label="單位")
        item_unit.set_sensitive(False)
        menu.append(item_unit)
        
        item_c = Gtk.RadioMenuItem(label="  °C")
        item_c.set_active(cfg["unit"] == "c")
        item_c.connect("activate", self._on_unit, "c")
        menu.append(item_c)
        
        item_f = Gtk.RadioMenuItem.new_with_label_from_widget(item_c, "  °F")
        item_f.set_active(cfg["unit"] == "f")
        item_f.connect("activate", self._on_unit, "f")
        menu.append(item_f)
        
        menu.append(Gtk.SeparatorMenuItem())
        
        # 開啟完整 GUI
        item_gui = Gtk.MenuItem(label="開啟設定 GUI...")
        item_gui.connect("activate", self._on_open_gui)
        menu.append(item_gui)
        
        # 服務開關
        item_toggle = Gtk.MenuItem(label="停止/啟動 服務")
        item_toggle.connect("activate", self._on_toggle_service)
        menu.append(item_toggle)
        
        menu.append(Gtk.SeparatorMenuItem())
        
        # 退出
        item_quit = Gtk.MenuItem(label="關閉狀態列")
        item_quit.connect("activate", lambda _: Gtk.main_quit())
        menu.append(item_quit)
        
        menu.show_all()
        self.indicator.set_menu(menu)
        self._refs = (item_cpu, item_gpu, item_c, item_f)  # 防 GC
    
    def _on_source(self, item, value):
        if not item.get_active():
            return
        cfg = load_config()
        if cfg["source"] != value:
            cfg["source"] = value
            save_config(cfg)
            apply_settings(cfg)
    
    def _on_unit(self, item, value):
        if not item.get_active():
            return
        cfg = load_config()
        if cfg["unit"] != value:
            cfg["unit"] = value
            save_config(cfg)
            apply_settings(cfg)
    
    def _on_open_gui(self, item):
        subprocess.Popen(["python3", GUI_PATH])
    
    def _on_toggle_service(self, item):
        s = get_service_status()
        action = "stop" if s == "active" else "start"
        subprocess.Popen(["pkexec", "systemctl", action, SERVICE])
    
    def _update_label(self):
        cfg = load_config()
        temp_c = get_temp()
        if temp_c is None:
            label = "--"
        elif cfg["unit"] == "f":
            label = f"{int(temp_c * 9/5 + 32)}°F"
        else:
            label = f"{temp_c}°C"
        
        src = cfg["source"].upper()
        self.indicator.set_label(f" {src} {label}", "Montech")
        return True


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Ctrl+C 能中斷
    MontechTray()
    Gtk.main()


if __name__ == "__main__":
    main()
