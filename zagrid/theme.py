"""Colors and small drawing helpers shared by the panel and the viewer."""
import ctypes

from PIL import Image, ImageDraw

BG = "#0e0e13"        # panel background
SURFACE = "#1a1a22"   # buttons, viewer header
BORDER = "#2a2a36"
FG = "#f2f2f5"
DIM = "#7c7c8a"

# Each state gets a two-color gradient (used for the orb and the bars).
STATE_COLORS = {
    "listening":    ("#ff4d6d", "#a855f7"),  # pink -> violet
    "transcribing": ("#a855f7", "#6366f1"),  # violet -> indigo
    "thinking":     ("#a855f7", "#6366f1"),
    "speaking":     ("#22d3ee", "#6366f1"),  # cyan -> indigo
    "done":         ("#34d399", "#22d3ee"),  # green -> cyan
    "retry":        ("#f59e0b", "#f97316"),  # amber
    "error":        ("#ef4444", "#f97316"),  # red
}


def blend(color_a, color_b, t):
    """Mix two "#rrggbb" colors. t=0 gives color_a, t=1 gives color_b."""
    a = [int(color_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(color_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def rounded_image(img, radius, background=BG):
    """Give a PIL image rounded corners by pasting it through a mask."""
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, img.width - 1, img.height - 1), radius, fill=255)
    out = Image.new("RGB", img.size, background)
    out.paste(img.convert("RGB"), (0, 0), mask)
    return out


def round_corners(win):
    """Ask Windows 11 to round a window's corners (no-op on Windows 10)."""
    win.update_idletasks()
    hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
    DWMWA_WINDOW_CORNER_PREFERENCE, ROUND = 33, ctypes.c_int(2)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
        ctypes.byref(ROUND), ctypes.sizeof(ROUND))
