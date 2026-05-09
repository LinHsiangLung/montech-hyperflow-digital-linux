#!/usr/bin/env python3
"""
Montech HyperFlow Digital 360 - Linux LCD 驅動 (完整版)

協定(逆向工程,2026-05):
  HID Output Report ID 0x07, 64 bytes
  
  byte 0:    百位 (0-9 顯示數字, 其他=空白; 推薦 0xFF)
  byte 1:    十位
  byte 2:    個位
  byte 3:    高 nibble = 柱狀圖段數 0-10
             bit 0     = 單位 (0=°C, 1=°F)
  byte 4:    來源 (0x00=CPU, !=0=GPU)
  byte 5-62: 0x00
  
  韌體 watchdog: 約 1 秒沒收到封包 LCD 熄滅
                需以 0.3-0.5 秒間隔持續推送
"""
import os, time, sys, glob, signal, logging
from pathlib import Path

# ==== 設定(可用環境變數覆蓋)====
HID_DEVICE = "/dev/hidraw5"
REPORT_ID  = 0x07
PKT_LEN    = 64

SOURCE   = os.environ.get('MONTECH_SOURCE', 'cpu')          # cpu / gpu
UNIT     = os.environ.get('MONTECH_UNIT',   'c')            # c / f
INTERVAL = float(os.environ.get('MONTECH_INTERVAL', '0.5'))

# 柱狀圖溫度區間(°C):每段對應幾度 → 0~MAX 線性映射到 0~10 段
BAR_MIN_C  = float(os.environ.get('MONTECH_BAR_MIN', '30'))   # 30°C 以下:0 段
BAR_MAX_C  = float(os.environ.get('MONTECH_BAR_MAX', '90'))   # 90°C 以上:10 段(滿格)
# ===============================

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s [%(levelname)s] %(message)s')
log = logging.getLogger('montechd')


def find_hwmon(name_match: str, label_match: str = None):
    for hwmon_dir in sorted(glob.glob('/sys/class/hwmon/hwmon*')):
        try:
            name = (Path(hwmon_dir) / 'name').read_text().strip()
        except FileNotFoundError:
            continue
        if name != name_match:
            continue
        for ti in sorted(glob.glob(f'{hwmon_dir}/temp*_input')):
            lf = ti.replace('_input', '_label')
            if label_match is None:
                return Path(ti)
            if Path(lf).exists() and Path(lf).read_text().strip() == label_match:
                return Path(ti)
    return None


def detect_sources():
    sources = {}
    p = find_hwmon('k10temp', 'Tctl') or find_hwmon('coretemp')
    if p: sources['cpu'] = p
    p = find_hwmon('amdgpu', 'edge')
    if p: sources['gpu'] = p
    return sources


def read_temp_c(path: Path) -> int:
    try:
        return int(path.read_text().strip()) // 1000
    except Exception as e:
        log.warning(f"讀 {path} 失敗: {e}")
        return -1


def temp_to_bar_segments(temp_c: float) -> int:
    """攝氏溫度 → 柱狀圖段數 (0~10)"""
    if temp_c <= BAR_MIN_C: return 0
    if temp_c >= BAR_MAX_C: return 10
    return int((temp_c - BAR_MIN_C) / (BAR_MAX_C - BAR_MIN_C) * 10)


def encode_packet(temp_display: int, temp_c_for_bar: float,
                  source: str, unit: str) -> bytes:
    """
    temp_display: 顯示在 LCD 的數字(已換算單位)
    temp_c_for_bar: 攝氏溫度(用來算柱狀圖段數,跟單位無關)
    """
    # 數字裁切
    if temp_display < 0:   temp_display = 0
    if temp_display > 199: temp_display = 199
    
    h = temp_display // 100
    t = (temp_display // 10) % 10
    o = temp_display % 10
    h_byte = h if h > 0 else 0xFF  # 百位 0 → 那位空白
    
    # byte 3: 柱狀圖 + 單位旗標
    bar = temp_to_bar_segments(temp_c_for_bar)
    unit_bit = 1 if unit == 'f' else 0
    byte3 = (bar << 4) | unit_bit
    
    # byte 4: 來源
    byte4 = 0x01 if source == 'gpu' else 0x00
    
    pkt = bytes([REPORT_ID, h_byte, t, o, byte3, byte4])
    return pkt.ljust(PKT_LEN, b'\x00')


def main():
    sources = detect_sources()
    log.info(f"偵測來源: { {k: str(v) for k,v in sources.items()} }")
    
    if SOURCE not in sources:
        log.error(f"找不到 {SOURCE!r},可用: {list(sources.keys())}")
        sys.exit(1)
    
    temp_path = sources[SOURCE]
    log.info(f"來源={SOURCE.upper()} | 單位=°{UNIT.upper()} | 間隔={INTERVAL}s | "
             f"柱狀圖區間={BAR_MIN_C}°C-{BAR_MAX_C}°C")
    
    if not os.path.exists(HID_DEVICE):
        log.error(f"找不到 {HID_DEVICE}")
        sys.exit(1)
    
    running = [True]
    def stop(*_):
        running[0] = False
        log.info("結束中...")
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    
    fd = os.open(HID_DEVICE, os.O_WRONLY)
    log.info("開始推送")
    
    try:
        while running[0]:
            temp_c = read_temp_c(temp_path)
            if temp_c >= 0:
                display = int(temp_c * 9 / 5 + 32) if UNIT == 'f' else temp_c
                pkt = encode_packet(display, temp_c, SOURCE, UNIT)
                os.write(fd, pkt)
            time.sleep(INTERVAL)
    finally:
        # 結束前送熄滅封包(讓 LCD 不要殘留)
        try:
            os.write(fd, bytes([REPORT_ID]).ljust(PKT_LEN, b'\x00'))
        except: pass
        os.close(fd)
        log.info("已關閉")


if __name__ == '__main__':
    main()
