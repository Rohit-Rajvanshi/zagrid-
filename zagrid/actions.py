"""Quick actions Claude can do without looking at the screen: open apps and
websites, media keys, and reading the clipboard."""
import ctypes
import difflib
import json
import os
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

from pynput.keyboard import Controller, Key

# Your own names for things: "spotify" -> what to open. Edit apps.json.
APPS_FILE = Path(__file__).parent.parent / "apps.json"
# Where Windows keeps Start menu shortcuts, for apps not in apps.json.
START_MENUS = [
    Path(os.environ.get("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs",
    Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
]
SEARCH = {
    "google": "https://www.google.com/search?q={}",
    "youtube": "https://www.youtube.com/results?search_query={}",
    "github": "https://github.com/search?q={}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={}",
    "maps": "https://www.google.com/maps/search/{}",
}
MEDIA_KEYS = {
    "play_pause": Key.media_play_pause, "next": Key.media_next,
    "previous": Key.media_previous, "volume_up": Key.media_volume_up,
    "volume_down": Key.media_volume_down, "mute": Key.media_volume_mute,
}
MAX_CLIPBOARD = 20_000  # characters sent to Claude


def app_names():
    return list(json.loads(APPS_FILE.read_text(encoding="utf-8")))


def open_app(name):
    """apps.json first, then a Start menu shortcut with a similar name."""
    name = name.lower().strip()
    apps = json.loads(APPS_FILE.read_text(encoding="utf-8"))
    match = difflib.get_close_matches(name, apps, n=1, cutoff=0.8)
    if match:
        os.startfile(apps[match[0]])  # path, program, URL or app link
        return f"Opened {match[0]}."
    shortcuts = {p.stem.lower(): p for folder in START_MENUS
                 if folder.exists() for p in folder.rglob("*.lnk")}
    match = difflib.get_close_matches(name, shortcuts, n=1, cutoff=0.6)
    if match:
        os.startfile(shortcuts[match[0]])
        return f"Opened {shortcuts[match[0]].stem}."
    return f"Couldn't find an app called {name}."


def open_web(site, query):
    """site "url" opens query as an address; otherwise searches that site."""
    if site == "url":
        url = query if query.startswith(("http://", "https://")) \
            else "https://" + query
    else:
        url = SEARCH[site].format(quote_plus(query))
    webbrowser.open(url)
    return f"Opened {url}"


def media(action, steps=1):
    keyboard = Controller()
    # Each volume press is about 2%; play/next/previous/mute press once.
    volume = action in ("volume_up", "volume_down")
    presses = max(1, min(int(steps), 25)) if volume else 1
    for _ in range(presses):
        keyboard.tap(MEDIA_KEYS[action])
    return "Done."


def read_clipboard():
    """The text on the clipboard, using the Windows API directly."""
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetClipboardData.restype = ctypes.c_void_p  # 64-bit handles
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    CF_UNICODETEXT = 13
    if not user32.OpenClipboard(None):
        return "Couldn't open the clipboard."
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return "The clipboard has no text (empty, or an image or file)."
        text = ctypes.wstring_at(kernel32.GlobalLock(handle))
        kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()
    if len(text) > MAX_CLIPBOARD:
        return text[:MAX_CLIPBOARD] + "\n[...cut off, it was longer]"
    return text or "The clipboard is empty."
