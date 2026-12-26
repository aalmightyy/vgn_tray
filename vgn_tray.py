import os
import sys
import threading
import time
from pathlib import Path
import hid
import pystray
from PIL import Image, ImageDraw, ImageFont

VGN_VID = 0x3554
VGN_PID = 0xF503
LOG_PATH = Path(os.environ.get("TEMP", str(Path.home() / "AppData/Local/Temp"))) / "vgn_tray.log"


def log(msg: str):
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def get_vgn_battery(debug=False):
    candidates = [
        d for d in hid.enumerate(VGN_VID, VGN_PID)
        if d.get("usage_page") == 0xFF02
    ]
    pkt = [0x08, 0x04] + [0x00] * 14 + [0x49]

    for d in candidates:
        for attempt in range(3):
            h = hid.device()
            try:
                h.open_path(d["path"])
                h.set_nonblocking(False)
                h.write(pkt)
                time.sleep(0.12)
                data = h.read(64, timeout_ms=300)
                if debug:
                    log(f"try={attempt} raw={data[:12] if data else None}")
                if data and len(data) >= 7 and 0 <= data[6] <= 100:
                    charging = data[5] not in (0x00, 0x02)
                    return data[6], charging
            except Exception as e:
                if debug:
                    log(f"err: {e}")
            finally:
                try:
                    h.close()
                except Exception:
                    pass
            time.sleep(0.1)
    return None, False


def create_icon(pct, charging=False):
    size = 64
    img = Image.new("RGBA", (size, size), (20, 22, 26, 255))
    draw = ImageDraw.Draw(img)

    if charging:
        color = (70, 180, 255, 255)
    elif pct is None:
        color = (130, 130, 130, 255)
    elif pct <= 20:
        color = (255, 70, 70, 255)
    elif pct <= 50:
        color = (255, 200, 60, 255)
    else:
        color = (70, 220, 120, 255)

    draw.rectangle([6, 6, 58, 58], outline=(95, 100, 110, 255), width=2)
    if pct is not None:
        fill_h = int(48 * pct / 100)
        draw.rectangle([10, 56 - fill_h, 54, 56], fill=color)

    label = "--" if pct is None else f"{pct}"
    try:
        font = ImageFont.truetype("arialbd.ttf", 24)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((size - tw) / 2, (size - th) / 2 - 1), label, fill=(255, 255, 255, 255), font=font)
    return img


def main():
    if "--debug" in sys.argv:
        pct, chg = get_vgn_battery(debug=True)
        print(f"VGN: pct={pct}, charging={chg}, log={LOG_PATH}")
        return

    state = {"running": True, "notified": False, "last_pct": None, "last_chg": False, "misses": 0}

    def update_readings(icon):
        pct, chg = get_vgn_battery(debug=False)
        if pct is not None:
            state["last_pct"] = pct
            state["last_chg"] = chg
            state["misses"] = 0
        else:
            state["misses"] += 1
            if state["misses"] >= 3:
                state["last_pct"] = None
                state["last_chg"] = False

        show_pct = state["last_pct"]
        show_chg = state["last_chg"]

        if show_pct is None:
            title = "VGN F1 MOBA: нет связи"
        elif show_chg:
            title = f"VGN F1 MOBA: {show_pct}% (зарядка)"
        else:
            title = f"VGN F1 MOBA: {show_pct}%"

        icon.title = title
        icon.icon = create_icon(show_pct, show_chg)

        if show_pct is not None and not show_chg and show_pct <= 15 and not state["notified"]:
            state["notified"] = True
            icon.notify(f"Заряд мыши {show_pct}%", "VGN Dragonfly F1 MOBA")
        elif show_pct is None or show_chg or show_pct > 20:
            state["notified"] = False

    def poll_loop(icon):
        while state["running"]:
            update_readings(icon)
            for _ in range(60):
                if not state["running"]:
                    break
                time.sleep(1)

    menu = pystray.Menu(
        pystray.MenuItem("Обновить сейчас", lambda i, it: threading.Thread(target=update_readings, args=(i,), daemon=True).start()),
        pystray.MenuItem("Открыть лог", lambda i, it: os.startfile(str(LOG_PATH)) if LOG_PATH.exists() else None),
        pystray.MenuItem("Выход", lambda i, it: (state.__setitem__("running", False), i.stop())),
    )

    icon = pystray.Icon("VGNMouseTray", create_icon(None, False), "VGN F1 MOBA...", menu)
    icon.run(lambda i: (setattr(i, "visible", True), threading.Thread(target=poll_loop, args=(i,), daemon=True).start()))


if __name__ == "__main__":
    main()