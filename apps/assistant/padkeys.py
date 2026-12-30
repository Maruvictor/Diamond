# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
"""Text and keyboard drawing shared by the controller apps."""
import functools
from tkinter import font

BG, PANEL, FOCUS = "#0e151f", "#1b2734", "#2f465b"
INK, MUTED, ACCENT, WARN = "#eef2f6", "#aab8c4", "#7fd4c1", "#ffc66e"
LAYERS = (("1234567890", "qwertyuiop", "asdfghjkl'", "zxcvbnm,.?"),
          ("1234567890", "QWERTYUIOP", "ASDFGHJKL\"", "ZXCVBNM;:!"),
          ("!@#$%^&*()", "-_=+[]{}\\|", "/<>~`\"';:,", "€£¥°•…¿¡§."))
ACTIONS = ("Shift", "Symbols", "Space", "Delete", "Send")
KEY = 34



def fill_screen(window, title):
    """Cover the display. The app runner has no window manager to do it."""
    window.title(title)
    window.geometry(f"{window.winfo_screenwidth()}x{window.winfo_screenheight()}+0+0")
    window.focus_force()


class Pad:
    """Expects win, canvas, w and h from the app."""
    layer, row, col = 0, 1, 0
    final = "Send"

    @functools.lru_cache(maxsize=16)
    def face(self, px, bold=False):
        return font.Font(self.win, family="DejaVu Sans", size=-px, weight="bold" if bold else "normal")

    def text(self, x, y, text, px=15, color=INK, bold=False, width=0, anchor="w"):
        f = self.face(px, bold)
        if width and f.measure(text) > width:
            while text and f.measure(text + "…") > width:
                text = text[:-1]
            text += "…"
        self.canvas.create_text(x, y, text=text, fill=color, anchor=anchor, font=f)

    def fill(self, x, y, w, h, color):
        self.canvas.create_rectangle(x, y, x + w, y + h, fill=color, outline="")

    def keyboard_height(self):
        return KEY * 5

    def draw_keyboard(self):
        y0, step = self.h - 34 - self.keyboard_height(), (self.w - 32) / 10
        for r, row in enumerate(LAYERS[self.layer]):
            for c, char in enumerate(row):
                active = (r, c) == (self.row, self.col)
                self.fill(16 + c * step, y0 + r * KEY, step - 3, KEY - 3, ACCENT if active else PANEL)
                self.text(16 + (c + .5) * step - 1, y0 + (r + .5) * KEY - 1, char, 16, BG if active else INK, active, anchor="center")
        for i, label in enumerate(ACTIONS):
            active = self.row == 4 and self.col // 2 == i
            lit = (i == 0 and self.layer == 1) or (i == 1 and self.layer == 2)
            label = self.final if i == 4 else label
            self.fill(16 + i * 2 * step, y0 + 4 * KEY, 2 * step - 3, KEY - 3, ACCENT if active else FOCUS if lit else PANEL)
            self.text(16 + (2 * i + 1) * step - 1, y0 + 4.5 * KEY - 1, label, 14, BG if active else INK, active, anchor="center")

    def pad_key(self, key):
        """Move on the keyboard. Returns a character, "delete", "send" or None."""
        if key in ("Up", "Down"):
            self.row = (self.row + (1 if key == "Down" else -1)) % 5
        elif key in ("Left", "Right"):
            step = 2 if self.row == 4 else 1
            self.col = (self.col + (step if key == "Right" else -step)) % 10
        elif key == "F1" and self.row < 4:
            char = LAYERS[self.layer][self.row][self.col]
            self.layer = 0 if self.layer == 1 else self.layer
            return char
        elif key == "F1":
            action = self.col // 2
            if action > 1:
                return (" ", "delete", "send")[action - 2]
            self.layer = 0 if self.layer == action + 1 else action + 1
        return {"F2": " ", "F3": "delete", "BackSpace": "delete", "F4": "send", "Return": "send", "KP_Enter": "send"}.get(key)
