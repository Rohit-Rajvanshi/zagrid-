"""Center-of-screen viewer for the full prompt, full reply, or screenshot.
Unlike the corner panel, this one takes focus (you clicked to open it),
so Esc closes it."""
import tkinter as tk

from PIL import Image, ImageTk

from zagrid.theme import BG, DIM, FG, SURFACE, round_corners


def _window(root, width, height, title):
    win = tk.Toplevel(root, bg=BG)
    win.overrideredirect(True)        # no title bar; we draw our own
    win.attributes("-topmost", True)
    x = (win.winfo_screenwidth() - width) // 2
    y = (win.winfo_screenheight() - height) // 2
    win.geometry(f"{width}x{height}+{x}+{y}")

    header = tk.Frame(win, bg=SURFACE)
    header.pack(fill="x")
    tk.Label(header, text=title.upper(), bg=SURFACE, fg=DIM,
             font=("Segoe UI Semibold", 9), padx=16, pady=10).pack(side="left")
    close = tk.Label(header, text="✕", bg=SURFACE, fg=DIM, cursor="hand2",
                     font=("Segoe UI", 11), padx=16)
    close.pack(side="right")
    close.bind("<Button-1>", lambda e: win.destroy())
    close.bind("<Enter>", lambda e: close.config(fg=FG))
    close.bind("<Leave>", lambda e: close.config(fg=DIM))

    win.bind("<Escape>", lambda e: win.destroy())
    round_corners(win)
    win.after(50, win.focus_force)
    return win


def show_text(root, title, text):
    s = root.winfo_fpixels("1i") / 96   # same DPI scaling as the panel
    win = _window(root, int(640 * s), int(460 * s), title)
    box = tk.Text(win, wrap="word", bg=BG, fg=FG, relief="flat",
                  font=("Segoe UI", 11), padx=int(20 * s), pady=int(16 * s),
                  highlightthickness=0, spacing2=4, spacing3=8,
                  insertbackground=BG, cursor="arrow")
    box.insert("1.0", text)
    box.config(state="disabled")      # read-only, but you can still copy
    box.pack(fill="both", expand=True)
    return win


def show_image(root, path):
    s = root.winfo_fpixels("1i") / 96
    img = Image.open(path)
    img.thumbnail((int(root.winfo_screenwidth() * 0.7),
                   int(root.winfo_screenheight() * 0.7)))
    win = _window(root, img.width, img.height + int(40 * s), "Screenshot")
    win.photo = ImageTk.PhotoImage(img)  # keep a reference
    tk.Label(win, image=win.photo, bg=BG).pack()
    return win
