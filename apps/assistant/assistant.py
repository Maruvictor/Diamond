#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
"""Diamond AI chat. The J36 runner sends A as F1, Y as F2, X as F3 and Start as F4."""
import functools
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import font

from providers import SERVICES, ChatError, Settings, list_models, stream

STATE = Path("/tmp/assistant-state")
CARDS = (Path("/tmp/assistant-share"), Path("/tmp/assistant-sd"))
BG, PANEL, FOCUS = "#0e151f", "#1b2734", "#2f465b"
INK, MUTED, ACCENT, WARN = "#eef2f6", "#aab8c4", "#7fd4c1", "#ffc66e"
LAYERS = (("1234567890", "qwertyuiop", "asdfghjkl'", "zxcvbnm,.?"),
          ("1234567890", "QWERTYUIOP", "ASDFGHJKL\"", "ZXCVBNM;:!"),
          ("!@#$%^&*()", "-_=+[]{}\\|", "/<>~`\"';:,", "€£¥°•…¿¡§."))
ACTIONS = ("Shift", "Symbols", "Space", "Delete", "Send")
KEY = 34


class Assistant:
    def __init__(self, root, folder=STATE, cards=CARDS):
        self.win, self.cards = root, cards
        self.settings = Settings(folder)
        self.names = list(SERVICES)
        self.chats = {name: [] for name in self.names}
        self.drafts = {name: "" for name in self.names}
        self.mode, self.name = "services", self.names[0]
        self.selected = self.scroll = self.top = 0
        self.keyboard, self.layer, self.row, self.col = True, 0, 1, 0
        self.key_text, self.models = "", []
        self.notice, self.busy, self.job = "", False, 0
        self.results = queue.SimpleQueue()
        self.canvas = tk.Canvas(root, highlightthickness=0, bg=BG)
        self.canvas.pack(fill="both", expand=True)
        self.load_card()
        root.bind("<Configure>", lambda e: self.draw() if e.widget == root else None)
        root.bind("<KeyPress>", self.key)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(80, self.poll)

    # Drawing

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

    @functools.lru_cache(maxsize=600)
    def wrap(self, paragraph, width):
        measure, lines, line = self.face(15).measure, [], ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}" if line else word
            if measure(candidate) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
            while measure(word) > width:
                cut = len(word)
                while cut > 1 and measure(word[:cut]) > width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        return lines + [line]

    def draw(self):
        self.w, self.h = self.win.winfo_width(), self.win.winfo_height()
        if self.w < 100 or self.h < 100:
            return
        self.canvas.delete("all")
        getattr(self, "draw_" + self.mode)()

    def header(self, title, note=""):
        self.text(20, 26, title, 22, INK, True, self.w - 260)
        self.text(self.w - 20, 27, note, 13, MUTED, width=230, anchor="e")

    def footer(self, hint):
        if self.notice:
            self.fill(0, self.h - 30, self.w, 30, PANEL)
        self.text(20, self.h - 15, self.notice or hint, 13, WARN if self.notice else MUTED, width=self.w - 40)

    def rows(self, items, status):
        visible = (self.h - 86) // 50
        self.top = min(max(self.selected - visible + 1, self.top), self.selected)
        for j, item in enumerate(items[self.top:self.top + visible]):
            y, active = 52 + j * 50, j + self.top == self.selected
            self.fill(16, y, self.w - 32, 44, FOCUS if active else PANEL)
            if active:
                self.fill(16, y, 4, 44, ACCENT)
            note, color = status(item)
            self.text(34, y + 22, SERVICES[item].name if item in SERVICES else item, 17, INK, active, self.w - 250)
            self.text(self.w - 32, y + 22, note, 14, color, anchor="e")

    def draw_services(self):
        self.header("AI chat")
        self.rows(self.names, lambda n: ("Ready", ACCENT) if self.settings.ready(n) else
                  ("Add server" if n == "custom" else "Add key", MUTED))
        self.footer("A  Open     X  Forget key     Y  Reload keys.txt     B  Close")

    def draw_models(self):
        self.header("Choose a model", SERVICES[self.name].name)
        if not self.models:
            self.text(self.w // 2, self.h // 2, "Loading models…" if self.busy else "No models to show",
                      17, MUTED, anchor="center")
        else:
            self.rows(self.models, lambda n: ("Current", ACCENT) if n == self.settings.model(self.name) else ("", MUTED))
        self.footer("A  Choose     B  Back")

    def draw_setup(self):
        service, custom = SERVICES[self.name], self.name == "custom"
        self.header(("Connect to " if custom else "Add a key for ") + service.name)
        steps = (["Use a server on your network that speaks the OpenAI format.", "",
                  "On your computer, make a folder named  ai  on the DIAMOND", "drive. Create  keys.txt  in it with this line:", "",
                  "    custom.url = http://192.168.1.20:11434/v1"] if custom else
                 ["1.  On your phone or computer, create an API key at", f"     {service.keys.removeprefix('https://')}", "",
                  "2.  Make a folder named  ai  on the DIAMOND drive.", "     Create  keys.txt  in it with this line:", "",
                  f"         {self.name} = your-key", "",
                  "3.  Eject the drive, come back here and press Y.", "     Then delete keys.txt from the drive."])
        for i, line in enumerate(steps):
            self.text(24, 72 + i * 27, line, 15, INK, width=self.w - 48)
        self.text(24, self.h - 62, "API use can be billed separately from a chat subscription.", 14, WARN, width=self.w - 48)
        self.footer("Y  Read keys.txt     B  Back" if custom else "Y  Read keys.txt     A  Type the key     B  Back")

    def draw_typing(self):
        self.header("Type the key", SERVICES[self.name].name)
        shown = "•" * max(0, len(self.key_text) - 4) + self.key_text[-4:]
        self.fill(16, 90, self.w - 32, 44, PANEL)
        self.text(28, 112, shown[-48:] + "▏", 16)
        self.text(24, 160, f"{len(self.key_text)} characters", 13, MUTED)
        self.draw_keyboard()
        self.footer("A  Type     X  Delete     Start  Save     B  Cancel")

    def draw_chat(self):
        self.header(SERVICES[self.name].name, self.settings.model(self.name))
        bottom = self.h - 34 - (self.keyboard_height() + 4 if self.keyboard else 0)
        self.fill(0, 48, self.w, 1, PANEL)
        height, width = 21, self.w - 48
        lines = []
        for message in self.chats[self.name]:
            mine = message["role"] == "user"
            lines.append(("You" if mine else SERVICES[self.name].name, WARN if mine else ACCENT, True))
            for paragraph in message["content"].replace("**", "").replace("\t", "    ").split("\n"):
                lines += [(line, INK, False) for line in self.wrap(paragraph, width)]
            lines.append(("", INK, False))
        view_bottom = bottom - 46
        visible = max(1, (view_bottom - 54) // height)
        self.page = max(1, visible - 1)
        self.scroll = max(0, min(self.scroll, len(lines) - visible))
        first = max(0, len(lines) - visible - self.scroll)
        if not lines:
            self.text(self.w // 2, (54 + view_bottom) // 2, f"Ask {SERVICES[self.name].name} anything", 17, MUTED, anchor="center")
        for i, (line, color, bold) in enumerate(lines[first:first + visible]):
            self.text(24, 66 + i * height, line, 15, color, bold)
        if len(lines) > visible:
            track = view_bottom - 58
            size = max(18, track * visible // len(lines))
            self.fill(self.w - 7, 56 + (track - size) * first // (len(lines) - visible), 3, size, FOCUS)
        self.fill(16, bottom - 40, self.w - 32, 36, PANEL)
        draft = self.drafts[self.name].replace("\n", " ") + "▏"
        while self.face(15).measure(draft) > self.w - 60:
            draft = draft[max(1, len(draft) // 40):]
        waiting = "Thinking…" if self.busy else ""
        self.text(28, bottom - 22, waiting or draft, 15, MUTED if waiting else INK)
        if self.keyboard:
            self.draw_keyboard()
            hint = "A  Type    X  Delete    Y  Space    Start  Send    L1/R1  Scroll    B  Hide"
        elif self.busy:
            hint = "Up/Down  Scroll     B  Stop"
        else:
            hint = "A  Write    Up/Down  Scroll    X  New chat    Y  Model    B  Back"
        self.footer(hint)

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
            label = "Save" if self.mode == "typing" and i == 4 else label
            self.fill(16 + i * 2 * step, y0 + 4 * KEY, 2 * step - 3, KEY - 3, ACCENT if active else FOCUS if lit else PANEL)
            self.text(16 + (2 * i + 1) * step - 1, y0 + 4.5 * KEY - 1, label, 14, BG if active else INK, active, anchor="center")

    # Input

    def key(self, event):
        key = event.keysym
        self.notice = ""
        if key == "Escape":
            return self.back()
        if self.mode in ("chat", "typing") and (self.keyboard or self.mode == "typing"):
            self.write(key, event.char)
        elif self.mode == "chat":
            if key in ("Up", "Prior"):
                self.scroll += 1 if key == "Up" else self.page
            elif key in ("Down", "Next"):
                self.scroll -= 1 if key == "Down" else self.page
            elif self.busy:
                pass
            elif key in ("F1", "Return"):
                self.keyboard = True
            elif key == "F2":
                self.pick_model()
            elif key == "F3":
                self.chats[self.name].clear()
                self.keyboard = True
            elif event.char.isprintable() and event.char:
                self.keyboard = True
                self.write(key, event.char)
        elif self.mode == "setup":
            if key == "F2":
                self.reload()
            elif key in ("F1", "Return") and self.name != "custom":
                self.mode, self.key_text = "typing", ""
        else:
            items = self.names if self.mode == "services" else self.models
            if key in ("Up", "Down", "Prior", "Next") and items:
                step = {"Up": -1, "Down": 1, "Prior": -5, "Next": 5}[key]
                self.selected = max(0, min(len(items) - 1, self.selected + step))
            elif key in ("F1", "F4", "Return") and items:
                self.open()
            elif key == "F2" and self.mode == "services":
                self.reload()
            elif key == "F3" and self.mode == "services":
                self.forget()
        self.draw()

    def write(self, key, char):
        if key in ("Up", "Down"):
            self.row = (self.row + (1 if key == "Down" else -1)) % 5
        elif key in ("Left", "Right"):
            step = 2 if self.row == 4 else 1
            self.col = (self.col + (step if key == "Right" else -step)) % 10
        elif key == "Prior":
            self.scroll += self.page if self.mode == "chat" else 0
        elif key == "Next":
            self.scroll -= self.page if self.mode == "chat" else 0
        elif key in ("F4", "Return", "KP_Enter"):
            self.submit()
        elif key == "F2":
            self.insert(" ")
        elif key in ("F3", "BackSpace"):
            self.insert(None)
        elif key == "F1":
            if self.row < 4:
                self.insert(LAYERS[self.layer][self.row][self.col])
                if self.layer == 1 and self.mode == "chat":
                    self.layer = 0
            else:
                action = self.col // 2
                if action < 2:
                    self.layer = 0 if self.layer == action + 1 else action + 1
                elif action == 4:
                    self.submit()
                else:
                    self.insert(" " if action == 2 else None)
        elif char and char.isprintable():
            self.insert(char)

    def insert(self, char):
        value = self.key_text if self.mode == "typing" else self.drafts[self.name]
        value = value[:-1] if char is None else (value + char)[:512 if self.mode == "typing" else 4000]
        if self.mode == "typing":
            self.key_text = value.strip()
        else:
            self.drafts[self.name] = value

    def submit(self):
        if self.mode == "typing":
            if self.key_text:
                self.settings.keys[self.name] = self.key_text
                self.key_text = ""
                self.persist("Key saved on this device.")
                self.enter()
            return
        text = self.drafts[self.name].strip()
        if not text or self.busy:
            return
        self.drafts[self.name] = ""
        self.keyboard, self.scroll, self.layer = False, 0, 0
        chat = self.chats[self.name]
        chat.append({"role": "user", "content": text})
        name, history = self.name, [dict(m) for m in chat]
        self.run(lambda job: self.receive(job, name, history))

    # Work on another thread. Only poll() touches the screen or the chats.

    def run(self, work):
        self.job += 1
        self.busy = True
        threading.Thread(target=work, args=(self.job,), daemon=True).start()

    def receive(self, job, name, history):
        try:
            for piece in stream(self.settings, name, history, lambda: self.job != job):
                self.results.put((job, "text", piece))
            self.results.put((job, "done", ""))
        except ChatError as error:
            self.results.put((job, "error", str(error)))
        except Exception as error:  # A thread must never leave the screen waiting.
            self.results.put((job, "error", f"Unexpected problem ({type(error).__name__})."))

    def poll(self):
        changed = False
        while not self.results.empty():
            job, kind, value = self.results.get()
            if job != self.job:
                continue
            changed = True
            chat = self.chats[self.name]
            if kind == "text":
                if not chat or chat[-1]["role"] != "assistant":
                    chat.append({"role": "assistant", "content": ""})
                chat[-1]["content"] += value
            elif kind == "models":
                self.busy, self.models = False, value
                current = self.settings.model(self.name)
                self.selected = value.index(current) if current in value else 0
            else:
                self.busy = False
                self.notice = value
                if self.mode == "chat" and chat and chat[-1]["role"] == "user":
                    self.notice = value or "The service sent an empty reply. Try again."
                    self.restore(chat)
        if changed:
            self.draw()
        self.win.after(120, self.poll)

    def restore(self, chat):
        """Return an unanswered message to the draft, so it can be sent again."""
        if self.mode == "chat" and chat and chat[-1]["role"] == "user":
            self.drafts[self.name] = chat.pop()["content"]
            self.keyboard = True

    # Navigation

    def open(self):
        if self.mode == "models":
            self.settings.models[self.name] = self.models[self.selected]
            self.persist("")
            self.mode = "chat"
            return
        self.name = self.names[self.selected]
        self.enter()

    def enter(self):
        self.scroll, self.keyboard = 0, not self.chats[self.name]
        if not self.settings.ready(self.name):
            self.mode = "setup"
        elif not self.settings.model(self.name):
            self.pick_model()
        else:
            self.mode = "chat"

    def pick_model(self):
        self.mode, self.models, self.selected, self.top = "models", [], 0, 0
        name = self.name

        def load(job):
            try:
                self.results.put((job, "models", list_models(self.settings, name)))
            except ChatError as error:
                self.results.put((job, "error", str(error)))
            except Exception as error:
                self.results.put((job, "error", f"Unexpected problem ({type(error).__name__})."))
        self.run(load)

    def back(self):
        if self.mode == "services":
            return self.close()
        if self.mode == "typing":
            self.mode, self.key_text = "setup", ""
        elif self.mode == "chat" and self.busy:
            self.stop()
            self.restore(self.chats[self.name])
        elif self.mode == "chat" and self.keyboard and self.chats[self.name]:
            self.keyboard = False
        elif self.mode == "models" and self.settings.model(self.name):
            self.stop()
            self.mode = "chat"
        else:
            self.stop()
            self.mode, self.selected, self.top = "services", self.names.index(self.name), 0
        self.draw()

    def stop(self):
        self.job += 1
        self.busy = False

    def persist(self, message):
        self.notice = message if self.settings.save() else "Private storage is unavailable. Kept until you close AI chat."

    def load_card(self):
        changed = self.settings.load_card(self.cards)
        if changed:
            self.persist("Keys copied to this device. Now delete keys.txt from the drive.")
        return changed

    def reload(self):
        if not self.load_card():
            self.notice = "No new keys found in ai/keys.txt."
        elif self.mode == "setup" and self.settings.ready(self.name):
            self.enter()

    def forget(self):
        name = self.names[self.selected]
        if self.settings.keys.pop("custom.url" if name == "custom" else name, None):
            self.settings.keys.pop(name, None)
            self.settings.models.pop(name, None)
            self.persist(f"{SERVICES[name].name} key removed from this device.")

    def close(self):
        self.stop()
        self.win.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    window.title("AI chat")
    window.attributes("-fullscreen", True)
    Assistant(window)
    window.mainloop()
