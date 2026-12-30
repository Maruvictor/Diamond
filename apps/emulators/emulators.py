#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
"""Retro game library. The J36 runner holds pad buttons down as keys:
A F1, Y F2, X F3, Start F4, Select F5, L1 Prior, R1 Next, B Escape."""
import json
import os
import queue
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path

from padkeys import ACCENT, BG, FOCUS, INK, MUTED, PANEL, WARN, Pad, fill_screen
from systems import PACKED, SYSTEMS, PlayError, bios_folder, plausible, save_name, scan, title, unpack

HERE = Path(__file__).resolve().parent
STATE = Path("/tmp/emulator-state")
ROOTS = (Path("/tmp/roms-share"), Path("/tmp/roms-sd"), Path("/tmp/roms-card"))
WORK = Path("/tmp/home/play")
ITEMS = ("Resume", "Save state", "Load state", "State slot  ‹ ›", "Fast forward on / off", "Stretch picture on / off", "Restart game", "Back to library")
TOASTS = ("State saved", "State loaded", "No saved state in this slot", "Could not save or load", "Fast forward on", "Fast forward off",
          "Slot 1", "Slot 2", "Slot 3", "Slot 4", "Start + Select opens the menu")
PROBLEMS = {"3": "The emulator could not be started.", "4": "This game file could not be read.",
            "5": "This game could not be opened. It may need a BIOS file or another version.", "6": "The display could not be opened."}


def artwork(folder):
    """The player has no font. Draw its menu and messages as pictures."""
    from PIL import Image, ImageDraw, ImageFont
    folder = Path(folder)
    if (folder / "toasts.bmp").exists():
        return
    folder.mkdir(parents=True, exist_ok=True)
    fonts = [ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{b}.ttf", s) for b, s in (("", 16), ("-Bold", 16))]
    row, width = 34, 330
    for name, on in (("menu", False), ("menu-on", True)):
        image = Image.new("RGB", (width, row * (len(ITEMS) + 2)), PANEL)
        draw = ImageDraw.Draw(image)
        draw.text((18, 8), "Game menu", fill=ACCENT, font=fonts[1])
        for i, item in enumerate(ITEMS):
            y = row * (i + 1)
            if on:
                draw.rectangle((0, y, width, y + row - 1), fill=ACCENT)
            draw.text((18, y + 7), item, fill=BG if on else INK, font=fonts[on])
        draw.text((18, row * (len(ITEMS) + 1) + 8), "A  Choose     B  Resume", fill=MUTED, font=fonts[0])
        image.save(folder / f"{name}.bmp")
    image = Image.new("RGB", (width, row * len(TOASTS)), PANEL)
    draw = ImageDraw.Draw(image)
    for i, text in enumerate(TOASTS):
        draw.text((width / 2, row * i + 17), text, fill=WARN, font=fonts[0], anchor="mm")
    image.save(folder / "toasts.bmp")


def count(number):
    return f"{number:,} game" + "s" * (number != 1)


class Emulators(Pad):
    final = "Find"

    def __init__(self, root, state=STATE, roots=ROOTS, work=WORK, launch=None):
        self.win, self.state, self.roots, self.work = root, Path(state), [Path(r) for r in roots if Path(r).is_dir()], Path(work)
        self.launch = launch or self.start
        self.canvas = tk.Canvas(root, highlightthickness=0, bg=BG)
        self.canvas.pack(fill="both", expand=True)
        self.recent, self.stars, self.cores, self.picks = [], [], {}, {}
        self.load()
        self.games, self.scanning, self.closed = {}, True, False
        self.mode, self.shelf, self.selected, self.top, self.query = "home", "", 0, 0, ""
        self.problem = os.environ.pop("DIAMOND_PLAY_ERROR", "")
        self.notice = PROBLEMS.get(self.problem, "")
        self.results = queue.SimpleQueue()
        root.bind("<Configure>", lambda e: self.draw() if e.widget == root else None)
        root.bind("<KeyPress>", self.key)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.rescan()
        root.after(60, self.poll)

    # Remembered choices. Paths are kept relative to their folder.

    def load(self):
        try:
            data = json.loads((self.state / "library.json").read_text())
            self.recent = [p for p in data["recent"] if isinstance(p, str)][:30]
            self.stars = [p for p in data["stars"] if isinstance(p, str)][:500]
            self.cores = {k: v for k, v in data["cores"].items() if k in SYSTEMS and v in [c[0] for c in SYSTEMS[k].cores]}
            # The card can be edited elsewhere. Accept known emulators only.
            known = {c[0] for s in SYSTEMS.values() for c in s.cores}
            self.picks = {k: v for k, v in data.get("picks", {}).items() if v in known}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    def store(self):
        temporary = None
        try:
            fd, temporary = tempfile.mkstemp(dir=self.state)
            with os.fdopen(fd, "w") as file:
                json.dump({"recent": self.recent, "stars": self.stars, "cores": self.cores, "picks": self.picks}, file)
            os.replace(temporary, self.state / "library.json")
            return True
        except OSError:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
            return False

    def mark(self, path):
        """Name a game without its mount point, which changes with the card."""
        for root in self.roots:
            if path.is_relative_to(root):
                return path.relative_to(root).as_posix()
        return path.name

    def rescan(self):
        self.scanning = True
        roots = list(self.roots)
        threading.Thread(target=lambda: self.results.put(scan(roots, lambda: self.closed)), daemon=True).start()

    def poll(self):
        if not self.results.empty():
            self.games, self.scanning = self.results.get(), False
            self.index = {self.mark(p): (k, p) for k, paths in self.games.items() for p in paths}
            self.resume()
            self.draw()
        if not self.closed:
            self.win.after(60, self.poll)

    def resume(self):
        """After a game, return to the place it was started from."""
        try:
            place = json.loads((self.work / "place.json").read_text())
            (self.work / "place.json").unlink()
            self.query, shelf = str(place["query"]), str(place["shelf"])
            if self.open(shelf):
                names = [self.mark(p) for _, p in self.items()]
                self.selected = names.index(place["game"]) if place["game"] in names else 0
                if self.problem == "5" and place["game"] in names:
                    self.retry(place["game"], place["tried"])
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def retry(self, name, tried):
        """Some games only start in one emulator. Find it and remember it."""
        system, path = self.index[name]
        left = [c for c, _ in SYSTEMS[system].cores if c not in tried]
        self.problem = ""
        if left and plausible(path, system, self.work / "game"):
            self.picks[name] = left[0]
            self.play(system, path, tried)
        elif self.picks.pop(name, None):
            self.store()

    # Lists

    def shelves(self):
        rows = [("recent", "Recently played", self.known(self.recent)), ("stars", "Favorites", self.known(self.stars))]
        rows = [(k, n, len(i)) for k, n, i in rows if i]
        return rows + [(k, SYSTEMS[k].name, len(p)) for k, p in self.games.items()]

    def known(self, marks):
        return [self.index[m] for m in marks if m in self.index] if self.games else []

    def items(self):
        if self.shelf == "search":
            text = self.query.casefold()
            return [(k, p) for k, paths in self.games.items() for p in paths if text in title(p).casefold()][:200] if text else []
        if self.shelf in ("recent", "stars"):
            return self.known(getattr(self, self.shelf))
        return [(self.shelf, p) for p in self.games.get(self.shelf, ())]

    def open(self, shelf):
        if shelf not in ("recent", "stars", "search") and shelf not in self.games:
            return False
        self.mode, self.shelf, self.selected, self.top = "list", shelf, 0, 0
        return True

    # Drawing

    def draw(self):
        self.w, self.h = self.win.winfo_width(), self.win.winfo_height()
        if self.w < 100 or self.h < 100 or self.closed:
            return
        self.canvas.delete("all")
        getattr(self, "draw_" + self.mode)()

    def footer(self, hint):
        self.fill(0, self.h - 30, self.w, 30, PANEL)
        self.text(16, self.h - 15, self.notice or hint, 13, WARN if self.notice else MUTED, width=self.w - 32)

    def rows(self, items, bottom):
        visible = max(1, (bottom - 52) // 42)
        self.page = visible
        self.selected = max(0, min(self.selected, len(items) - 1))
        self.top = max(0, min(max(self.selected - visible + 1, self.top), self.selected))
        for j, (name, note) in enumerate(items[self.top:self.top + visible]):
            y, active = 52 + j * 42, j + self.top == self.selected
            self.fill(16, y, self.w - 32, 38, FOCUS if active else PANEL)
            if active:
                self.fill(16, y, 4, 38, ACCENT)
            self.text(34, y + 19, name, 16, INK, active, self.w - 220)
            self.text(self.w - 30, y + 19, note, 13, MUTED, width=150, anchor="e")
        if len(items) > visible:
            track = bottom - 56
            size = max(16, track * visible // len(items))
            self.fill(self.w - 9, 52 + (track - size) * self.top // (len(items) - visible), 3, size, FOCUS)

    def draw_home(self):
        self.text(20, 26, "Retro games", 22, INK, True)
        shelves = self.shelves()
        if self.scanning and not shelves:
            self.text(self.w // 2, self.h // 2, "Looking for games…", 18, MUTED, anchor="center")
        elif not shelves:
            for i, line in enumerate(("No games found yet.", "", "Use the game card from your device, or make a folder named  roms",
                                      "on the VIRTUA drive with one folder for each system:", "",
                                      "    roms/gba     roms/snes     roms/ps1     roms/arcade", "",
                                      "BIOS files go in  roms/bios.  Then come back and press Y.")):
                self.text(24, 84 + i * 28, line, 15, INK, width=self.w - 48)
        else:
            self.text(self.w - 20, 27, count(sum(len(p) for p in self.games.values())), 13, MUTED, anchor="e")
            self.rows([(name, f"{count:,}") for _, name, count in shelves], self.h - 34)
        self.footer("A  Open     Start  Search     Y  Look again     B  Close")

    def core(self, system):
        return self.cores.get(system) or SYSTEMS[system].cores[0][0]

    def draw_list(self):
        names = {"recent": "Recently played", "stars": "Favorites", "search": f"“{self.query}”"}
        self.text(20, 26, names.get(self.shelf) or SYSTEMS[self.shelf].name, 22, INK, True, self.w - 260)
        items = self.items()
        note = "" if self.shelf in names else dict(SYSTEMS[self.shelf].cores)[self.core(self.shelf)]
        self.text(self.w - 20, 27, note or count(len(items)), 13, MUTED, width=230, anchor="e")
        if items:
            self.rows([(("★  " if self.mark(p) in self.stars else "") + title(p), SYSTEMS[k].name if self.shelf in names else p.suffix[1:].upper())
                       for k, p in items], self.h - 34)
        else:
            self.text(self.w // 2, self.h // 2, "No games here", 17, MUTED, anchor="center")
        switch = "     Y  Emulator" if self.shelf not in names and len(SYSTEMS[self.shelf].cores) > 1 else ""
        self.footer(f"A  Play     X  Favorite{switch}     L1/R1  Page     ‹ ›  Letter     B  Back")

    def draw_find(self):
        self.fill(16, 8, self.w - 32, 36, PANEL)
        self.text(28, 26, self.query + "▏" if self.query else "Search all games", 16, INK if self.query else MUTED)
        self.shelf = "search"
        self.rows([(title(p), SYSTEMS[k].name) for k, p in self.items()], self.h - 34 - self.keyboard_height())
        self.draw_keyboard()
        self.footer("A  Type     X  Delete     Start  Show results     B  Back")

    # Input

    def key(self, event):
        key = event.keysym
        self.notice = ""
        if key == "Escape":
            if self.mode == "home":
                return self.close()
            self.mode, self.selected, self.top = "home", 0, 0
        elif self.mode == "find":
            typed = self.pad_key(key)
            if typed == "send":
                if self.items():
                    self.open("search")
            elif typed == "delete":
                self.query = self.query[:-1]
            elif typed or (event.char and event.char.isprintable()):
                self.query = (self.query + (typed or event.char))[:40]
        elif key in ("Up", "Down"):
            count = len(self.shelves() if self.mode == "home" else self.items())
            self.selected = (self.selected + (1 if key == "Down" else -1)) % max(1, count)
        elif key in ("Prior", "Next"):
            self.selected = max(0, self.selected + (self.page if key == "Next" else -self.page))
        elif key in ("Left", "Right") and self.mode == "list":
            self.letter(1 if key == "Right" else -1)
        elif key in ("F1", "Return") or (key == "F4" and self.mode == "list"):
            if self.mode == "home":
                shelves = self.shelves()
                if shelves:
                    self.open(shelves[self.selected][0])
            elif self.items():
                return self.play(*self.items()[self.selected])
        elif key == "F4":
            self.mode, self.query, self.selected, self.top = "find", "", 0, 0
        elif key == "F2" and self.mode == "home":
            self.rescan()
        elif key == "F2" and self.shelf in SYSTEMS:
            names = [c[0] for c in SYSTEMS[self.shelf].cores]
            if len(names) > 1:
                self.picks = {k: v for k, v in self.picks.items() if v not in names}
                self.cores[self.shelf] = names[(names.index(self.core(self.shelf)) + 1) % len(names)]
                self.store()
                self.notice = "Now using " + dict(SYSTEMS[self.shelf].cores)[self.core(self.shelf)] + ". Save states do not carry over."
        elif key == "F3" and self.mode == "list" and self.items():
            name = self.mark(self.items()[self.selected][1])
            self.stars = [s for s in self.stars if s != name] if name in self.stars else [name] + self.stars
            self.store()
        self.draw()

    def letter(self, step):
        items = self.items()
        letters = [title(p)[:1].casefold() for _, p in items]
        if not letters:
            return
        here = letters[self.selected]
        i = self.selected
        while 0 <= i < len(items) and letters[i] == here:
            i += step
        if step < 0 and i >= 0:
            i = letters.index(letters[i])
        self.selected = max(0, min(len(items) - 1, i))

    def play(self, system, path, tried=()):
        self.notice = "Starting…"
        self.draw()
        self.win.update_idletasks()
        try:
            game = unpack(path, system, self.work / "game") if path.suffix[1:].lower() in PACKED and system != "arcade" else path
            saves = self.state / "saves" / system
            try:
                saves.mkdir(parents=True, exist_ok=True)
            except OSError:
                saves = self.work / "saves"  # still playable, but only for this session
                saves.mkdir(parents=True, exist_ok=True)
            artwork(self.work / "art")
            spare = self.work / "system"
            spare.mkdir(exist_ok=True)
            name = self.mark(path)
            core = self.picks.get(name)
            if core not in [c for c, _ in SYSTEMS[system].cores]:
                core = self.core(system)
            self.recent = ([name] + [r for r in self.recent if r != name])[:30]
            self.store()
            (self.work / "place.json").write_text(json.dumps({"shelf": self.shelf, "query": self.query, "game": name, "tried": [*tried, core]}))
            command = [str(HERE / "bin/player"), str(HERE / f"cores/{core}.so"), str(game), str(saves),
                       str(bios_folder(self.roots, spare)), str(self.work / "art"), save_name(path)]
        except (OSError, PlayError) as error:
            self.notice = str(error) if isinstance(error, PlayError) else "This game could not be started."
            return self.draw()
        self.launch(command)

    def start(self, command):
        # Replace this process. The app runner keeps watching the same one.
        self.closed = True
        self.win.destroy()
        os.environ["DIAMOND_LIBRARY"] = str(HERE / "emulators.py")
        os.execv(command[0], command)

    def close(self):
        self.closed = True
        self.win.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    fill_screen(window, "Retro games")
    Emulators(window)
    window.mainloop()
    sys.exit(0)
