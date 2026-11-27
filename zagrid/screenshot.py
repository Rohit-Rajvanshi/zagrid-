"""Capture the screen: the window you were using, or its whole monitor."""
import contextlib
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

user32 = ctypes.windll.user32
DWMWA_EXTENDED_FRAME_BOUNDS = 9  # "the part of the window you can see"
MONITOR_DEFAULTTONEAREST = 2


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def window_rect(hwnd):
    """(left, top, right, bottom) of a window's visible edges. GetWindowRect
    would include an invisible ~7px resize border on Windows 10/11."""
    rect = wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect),
        ctypes.sizeof(rect))
    return (rect.left, rect.top, rect.right, rect.bottom)


def monitor_rect(hwnd):
    """The whole monitor the window is on (the main one if hwnd is 0)."""
    monitor = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(monitor, ctypes.byref(info))
    r = info.rcMonitor
    return (r.left, r.top, r.right, r.bottom)


def window_title(hwnd):
    length = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def grab(hwnd, full_screen=False):
    rect = monitor_rect(hwnd) if full_screen or not hwnd else window_rect(hwnd)
    # all_screens=True so windows on a second monitor work too
    return ImageGrab.grab(bbox=rect, all_screens=True)


class ScreenContext:
    """What was in front of you when Zagrid woke up. The picture is taken
    right away (before the panel can cover anything) but stays on this PC:
    Claude only gets it if it calls look_at_screen."""

    def __init__(self):
        self.hwnd = user32.GetForegroundWindow()  # handle = window's ID
        self.title = window_title(self.hwnd) if self.hwnd else ""
        self._first = grab(self.hwnd) if self.hwnd else None

    def look(self, full_screen=False, hidden=contextlib.nullcontext):
        """Save a screenshot and return its path. The first look at the
        window reuses the picture from wake-up; later ones are fresh.
        hidden: a context manager that hides the panel while grabbing."""
        if not full_screen and self._first is not None:
            image, self._first = self._first, None
        else:
            with hidden():
                image = grab(self.hwnd, full_screen)
        SCREENSHOT_DIR.mkdir(exist_ok=True)  # create folder on first run
        path = SCREENSHOT_DIR / f"{datetime.now():%Y-%m-%d_%H-%M-%S}.png"
        image.save(path)
        return path
