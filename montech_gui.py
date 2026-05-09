#!/usr/bin/env python3
"""Montech HyperFlow Digital 360 - 設定 GUI (美化版)"""
import gi, subprocess, json
from pathlib import Path

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib, Gdk

CONFIG_DIR  = Path.home() / ".config" / "montech"
CONFIG_FILE = CONFIG_DIR / "config.json"
SERVICE     = "montechd"

DEFAULTS = {
    "source":   "cpu",
    "unit":     "c",
    "interval": "0.5",
    "bar_min":  "30",
    "bar_max":  "90",
}

# 自訂 CSS — 橘色選中按鈕、深色主題
CSS = """
window {
    background: #1e1e1e;
}
label {
    color: #e0e0e0;
}
.title-label {
    font-size: 18px;
    font-weight: bold;
    color: #ffffff;
}
.section-label {
    font-size: 11px;
    font-weight: bold;
    color: #999;
}
/* 分段按鈕 (CPU/GPU, °C/°F) */
.toggle-segment {
    background: #2d2d2d;
    color: #aaa;
    border: 1px solid #3a3a3a;
    border-radius: 0;
    padding: 12px 0;
    font-size: 14px;
    font-weight: bold;
    transition: all 200ms ease;
}
.toggle-segment:hover {
    background: #3a3a3a;
    color: #fff;
}
.toggle-segment.active {
    background: #ff6b1a;
    color: #fff;
    border-color: #ff6b1a;
}
.toggle-segment.left {
    border-radius: 8px 0 0 8px;
}
.toggle-segment.right {
    border-radius: 0 8px 8px 0;
    border-left: none;
}
/* 狀態指示燈 */
.status-on {
    color: #43a047;
    font-size: 16px;
}
.status-off {
    color: #888;
    font-size: 16px;
}
.status-error {
    color: #e53935;
    font-size: 16px;
}
/* 主要按鈕 */
.primary-button {
    background: #ff6b1a;
    color: #fff;
    border: none;
    border-radius: 8px;
    padding: 12px;
    font-size: 14px;
    font-weight: bold;
}
.primary-button:hover {
    background: #ff8033;
}
.primary-button:disabled {
    background: #555;
    color: #999;
}
/* 次要按鈕 */
.secondary-button {
    background: #3a3a3a;
    color: #fff;
    border: 1px solid #4a4a4a;
    border-radius: 6px;
    padding: 6px 16px;
}
.secondary-button:hover {
    background: #4a4a4a;
}
spinbutton {
    background: #2d2d2d;
    color: #fff;
    border: 1px solid #3a3a3a;
    border-radius: 4px;
}
spinbutton entry {
    background: transparent;
    color: #fff;
}
"""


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


def apply_to_service(cfg):
    override_dir = "/etc/systemd/system/montechd.service.d"
    override_file = f"{override_dir}/override.conf"
    
    content = "[Service]\n"
    for key, env_name in [("source","MONTECH_SOURCE"), ("unit","MONTECH_UNIT"),
                          ("interval","MONTECH_INTERVAL"),
                          ("bar_min","MONTECH_BAR_MIN"), ("bar_max","MONTECH_BAR_MAX")]:
        content += f'Environment="{env_name}={cfg[key]}"\n'
    
    cmd = f"""mkdir -p {override_dir} && cat > {override_file} << 'EOF'
{content}
EOF
systemctl daemon-reload && systemctl restart {SERVICE}"""
    
    r = subprocess.run(["pkexec", "bash", "-c", cmd],
                       capture_output=True, text=True)
    return r.returncode == 0, r.stderr


def get_service_status():
    r = subprocess.run(["systemctl", "is-active", SERVICE],
                       capture_output=True, text=True)
    return r.stdout.strip()


def toggle_service(active: bool):
    action = "start" if active else "stop"
    subprocess.run(["pkexec", "systemctl", action, SERVICE])


class SegmentedToggle(Gtk.Box):
    """像 iOS 的兩段切換按鈕"""
    def __init__(self, options, initial, on_change):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.options = options  # [(value, label), ...]
        self.value = initial
        self.on_change = on_change
        self.buttons = {}
        
        for i, (val, label) in enumerate(options):
            btn = Gtk.Button(label=label)
            ctx = btn.get_style_context()
            ctx.add_class("toggle-segment")
            ctx.add_class("left" if i == 0 else "right")
            btn.set_hexpand(True)
            btn.connect("clicked", self._on_click, val)
            self.pack_start(btn, True, True, 0)
            self.buttons[val] = btn
        
        self._update()
    
    def _on_click(self, btn, val):
        if self.value != val:
            self.value = val
            self._update()
            self.on_change(val)
    
    def _update(self):
        for val, btn in self.buttons.items():
            ctx = btn.get_style_context()
            if val == self.value:
                ctx.add_class("active")
            else:
                ctx.remove_class("active")
    
    def set_value(self, val):
        self.value = val
        self._update()


class MontechGUI(Gtk.Window):
    def __init__(self):
        super().__init__(title="Montech HyperFlow Digital")
        self.set_default_size(420, 460)
        self.set_resizable(False)
        self.set_border_width(24)
        self.set_position(Gtk.WindowPosition.CENTER)
        
        # 套用 CSS
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        
        self.cfg = load_config()
        self._build_ui()
        self._refresh_status()
        GLib.timeout_add_seconds(2, self._refresh_status)
    
    def _build_ui(self):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        self.add(outer)
        
        # 標題
        title = Gtk.Label(label="MONTECH LCD")
        title.get_style_context().add_class("title-label")
        title.set_halign(Gtk.Align.START)
        outer.pack_start(title, False, False, 0)
        
        # ── 顯示來源 ─────────
        outer.pack_start(self._section("顯示來源"), False, False, 0)
        self.toggle_source = SegmentedToggle(
            [("cpu", "CPU"), ("gpu", "GPU")],
            self.cfg["source"],
            lambda v: None
        )
        outer.pack_start(self.toggle_source, False, False, 0)
        
        # ── 溫度單位 ─────────
        outer.pack_start(self._section("溫度單位"), False, False, 0)
        self.toggle_unit = SegmentedToggle(
            [("c", "°C"), ("f", "°F")],
            self.cfg["unit"],
            lambda v: None
        )
        outer.pack_start(self.toggle_unit, False, False, 0)
        
        # ── 柱狀圖區間 ─────────
        outer.pack_start(self._section("柱狀圖溫度區間 (°C)"), False, False, 0)
        bar_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        
        min_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        lbl_min = Gtk.Label(label="空格時")
        lbl_min.set_halign(Gtk.Align.START)
        lbl_min.get_style_context().add_class("section-label")
        min_box.pack_start(lbl_min, False, False, 0)
        self.spin_min = Gtk.SpinButton.new_with_range(0, 200, 1)
        self.spin_min.set_value(int(float(self.cfg["bar_min"])))
        min_box.pack_start(self.spin_min, False, False, 0)
        bar_box.pack_start(min_box, True, True, 0)
        
        max_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        lbl_max = Gtk.Label(label="滿格時")
        lbl_max.set_halign(Gtk.Align.START)
        lbl_max.get_style_context().add_class("section-label")
        max_box.pack_start(lbl_max, False, False, 0)
        self.spin_max = Gtk.SpinButton.new_with_range(0, 200, 1)
        self.spin_max.set_value(int(float(self.cfg["bar_max"])))
        max_box.pack_start(self.spin_max, False, False, 0)
        bar_box.pack_start(max_box, True, True, 0)
        
        outer.pack_start(bar_box, False, False, 0)
        
        # 中間留白
        outer.pack_start(Gtk.Box(), True, True, 0)
        
        # ── 服務狀態 ─────────
        svc_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.lbl_status = Gtk.Label(label="●")
        self.lbl_status.set_halign(Gtk.Align.START)
        svc_box.pack_start(self.lbl_status, True, True, 0)
        self.btn_toggle = Gtk.Button(label="...")
        self.btn_toggle.get_style_context().add_class("secondary-button")
        self.btn_toggle.connect("clicked", self.on_toggle_service)
        svc_box.pack_start(self.btn_toggle, False, False, 0)
        outer.pack_start(svc_box, False, False, 0)
        
        # ── 套用按鈕 ─────────
        self.btn_apply = Gtk.Button(label="套用設定")
        self.btn_apply.get_style_context().add_class("primary-button")
        self.btn_apply.connect("clicked", self.on_apply)
        outer.pack_start(self.btn_apply, False, False, 0)
    
    def _section(self, text):
        l = Gtk.Label(label=text)
        l.set_halign(Gtk.Align.START)
        l.get_style_context().add_class("section-label")
        return l
    
    def _refresh_status(self):
        s = get_service_status()
        if s == "active":
            self.lbl_status.set_markup("<span foreground='#43a047'>● 服務執行中</span>")
            self.btn_toggle.set_label("停止")
        elif s == "inactive":
            self.lbl_status.set_markup("<span foreground='#888'>○ 服務已停止</span>")
            self.btn_toggle.set_label("啟動")
        else:
            self.lbl_status.set_markup(f"<span foreground='#e53935'>● {s}</span>")
            self.btn_toggle.set_label("啟動")
        return True
    
    def on_toggle_service(self, btn):
        s = get_service_status()
        toggle_service(s != "active")
        GLib.timeout_add(500, self._refresh_status)
    
    def on_apply(self, btn):
        self.cfg["source"]  = self.toggle_source.value
        self.cfg["unit"]    = self.toggle_unit.value
        self.cfg["bar_min"] = str(self.spin_min.get_value_as_int())
        self.cfg["bar_max"] = str(self.spin_max.get_value_as_int())
        save_config(self.cfg)
        
        self.btn_apply.set_label("套用中...")
        self.btn_apply.set_sensitive(False)
        
        def do_apply():
            ok, err = apply_to_service(self.cfg)
            self.btn_apply.set_sensitive(True)
            if ok:
                self.btn_apply.set_label("✓ 已套用")
                GLib.timeout_add_seconds(2, lambda: (
                    self.btn_apply.set_label("套用設定"), False)[1])
            else:
                self.btn_apply.set_label("套用失敗")
                dlg = Gtk.MessageDialog(
                    transient_for=self,
                    flags=Gtk.DialogFlags.MODAL,
                    message_type=Gtk.MessageType.ERROR,
                    buttons=Gtk.ButtonsType.OK,
                    text="套用失敗"
                )
                dlg.format_secondary_text(err or "未知錯誤")
                dlg.run(); dlg.destroy()
            return False
        
        GLib.idle_add(do_apply)


def main():
    win = MontechGUI()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
