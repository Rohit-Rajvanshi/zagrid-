"""Capture the active window."""
import ctypes
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from PIL import ImageGrab

SCREENSHOT_DIR = Path(__file__).parent.parent / "screenshots"

# Tell Windows we handle display scaling ourselves. Without this, on a
# 125%/150% scaled screen Windows reports "fake" smaller coordinates and
# the screenshot ends up cropped. Must run before any other window calls.
ctypes.windll.shcore.SetProcessDpiAwareness(2)

DWMWA_EXTENDED_FRAME_BOUNDS = 9  # "the part of the window you can see"


def get_active_window_rect():
    """Return (left, top, right, bottom) of the window that has focus."""
    hwnd = ctypes.windll.user32.GetForegroundWindow()  # handle = window's ID
    if not hwnd:
        return None

    rect = wintypes.RECT()
    # GetWindowRect would include an invisible ~7px resize border on
    # Windows 10/11; DwmGetWindowAttribute gives the visible edges instead.
    ctypes.windll.dwmapi.DwmGetWindowAttribute(
        hwnd,
        DWMWA_EXTENDED_FRAME_BOUNDS,
        ctypes.byref(rect),
        ctypes.sizeof(rect),
    )
    return (rect.left, rect.top, rect.right, rect.bottom)


def save_screenshot():
    """Screenshot the active window, save it as a PNG, return the path."""
    rect = get_active_window_rect()
    if rect is None:
        return None

    SCREENSHOT_DIR.mkdir(exist_ok=True)  # create folder on first run
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = SCREENSHOT_DIR / f"{timestamp}.png"

    # all_screens=True so windows on a second monitor work too
    image = ImageGrab.grab(bbox=rect, all_screens=True)
    image.save(path)
    return path
