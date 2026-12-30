#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
"""Offline maps. The J36 runner sends A as F1, Y as F2, X as F3 and Start as F4."""
import json
import math
import os
import queue
import tempfile
import threading
import tkinter as tk
import unicodedata
from collections import OrderedDict
from pathlib import Path

from padkeys import ACCENT, BG, FOCUS, INK, MUTED, PANEL, WARN, Pad
from tiles import SIZE, Library, project, unproject

STATE = Path("/tmp/maps-state")
FOLDERS = (Path("/tmp/maps-share"), Path("/tmp/maps-sd"))
KEEP = 24


def plain(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


class Maps(Pad):
    final = "Find"

    def __init__(self, root, folder=STATE, folders=FOLDERS):
        self.win, self.state, self.folders = root, Path(folder), folders
        self.canvas = tk.Canvas(root, highlightthickness=0, bg=BG)
        self.canvas.pack(fill="both", expand=True)
        self.lon, self.lat, self.zoom, self.saved = 10.0, 30.0, 2, []
        self.load()
        self.mode, self.notice, self.query = "map", "", ""
        self.selected = self.top = 0
        self.places, self.hits, self.indexing = [], [], False
        self.cache, self.photos = OrderedDict(), {}
        self.jobs, self.results = queue.LifoQueue(), queue.SimpleQueue()
        self.pending, self.wanted, self.closed = set(), set(), False
        self.library = Library(folders)
        self.fit()
        if self.library.problems:
            self.notice = "Cannot open " + self.library.problems[0]
        root.bind("<Configure>", lambda e: self.draw() if e.widget == root else None)
        root.bind("<KeyPress>", self.key)
        root.protocol("WM_DELETE_WINDOW", self.close)
        threading.Thread(target=self.work, daemon=True).start()
        root.after(60, self.poll)

    # Saved view and places

    def load(self):
        try:
            data = json.loads((self.state / "view.json").read_text())
            lon, lat, zoom = float(data["lon"]), float(data["lat"]), int(data["zoom"])
            if math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -85 <= lat <= 85 and 0 <= zoom <= 18:
                self.lon, self.lat, self.zoom = lon, lat, zoom
            self.saved = [[str(n)[:80], float(x), float(y), int(z)] for n, x, y, z in data["saved"]][:50]
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def store(self, name="view.json", data=None):
        data = data if data is not None else {"lon": self.lon, "lat": self.lat, "zoom": self.zoom, "saved": self.saved}
        temporary = None
        try:
            fd, temporary = tempfile.mkstemp(dir=self.state)
            with os.fdopen(fd, "w") as file:
                json.dump(data, file)
            os.replace(temporary, self.state / name)
            return True
        except OSError:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
            return False

    def fit(self):
        """Start inside a map when the saved view shows nothing."""
        maps = self.library.maps
        if not maps:
            return
        self.zoom = min(self.zoom, self.library.max + 2)
        if any(m.box[0] <= self.lon <= m.box[2] and m.box[1] <= self.lat <= m.box[3] for m in maps):
            return
        self.show(maps[0])

    def show(self, archive):
        west, south, east, north = archive.box
        self.lon, self.lat = (west + east) / 2, (south + north) / 2
        for zoom in range(archive.max, -1, -1):
            x0, y0 = project(west, north, zoom)
            x1, y1 = project(east, south, zoom)
            if (x1 - x0) * SIZE < 900 and (y1 - y0) * SIZE < 700:
                break
        self.zoom = zoom

    # Rendering happens on one worker thread, newest request first.

    def work(self):
        while not self.closed:
            job = self.jobs.get()
            if job is None:
                return
            library, key = job
            if library is not self.library or key not in self.wanted:
                self.results.put(("skip", key, None))
                continue
            try:
                self.results.put(("tile", key, library.draw(*key)))
            except Exception as error:  # A damaged tile must not stop the map.
                print("Maps:", key, type(error).__name__, flush=True)
                self.results.put(("tile", key, None))

    def index(self):
        """Read place names once for each map file and remember them."""
        self.indexing = True
        library = self.library

        def scan():
            places, seen = [], set()
            for archive in library.maps:
                info = archive.path.stat()
                name = f"places-{info.st_size:x}-{info.st_mtime_ns:x}.json"
                try:
                    found = json.loads((self.state / name).read_text())
                except (OSError, ValueError):
                    try:
                        found = library.places(type(archive)(archive.path), lambda: self.closed)
                    except Exception as error:
                        print("Maps index:", type(error).__name__, flush=True)
                        continue
                    if self.closed:
                        return
                    self.store(name, found)
                for item in found:
                    key = (item[0], round(item[2], 1), round(item[3], 1))
                    if key not in seen:
                        seen.add(key)
                        places.append((plain(item[0]), plain(item[1]), item))
            self.results.put(("places", library, places))
        threading.Thread(target=scan, daemon=True).start()

    def poll(self):
        changed = False
        while not self.results.empty():
            kind, key, value = self.results.get()
            if kind == "places":
                self.places, self.indexing = value, False
                self.find()
                changed = True
                continue
            self.pending.discard(key)
            if kind == "tile":
                self.cache[key] = value
                while len(self.cache) > KEEP:
                    old, _ = self.cache.popitem(last=False)
                    self.photos.pop(old, None)
                changed = True
            elif key in self.wanted:
                changed = True
        if changed:
            self.draw()
        self.win.after(60, self.poll)

    # Drawing

    def draw(self):
        self.w, self.h = self.win.winfo_width(), self.win.winfo_height()
        if self.w < 100 or self.h < 100 or self.closed:
            return
        self.canvas.delete("all")
        if not self.library.maps:
            self.draw_empty()
        else:
            getattr(self, "draw_" + self.mode)()

    def footer(self, hint):
        self.fill(0, self.h - 30, self.w, 30, PANEL)
        self.text(16, self.h - 15, self.notice or hint, 13, WARN if self.notice else MUTED, width=self.w - 32)

    def draw_empty(self):
        self.text(20, 26, "Maps", 22, INK, True)
        for i, line in enumerate(("No maps on this card yet.", "",
                                  "1.  On a computer, cut out a region with the free pmtiles tool.",
                                  "     See apps/maps/README.md for the commands.", "",
                                  "2.  Make a folder named  maps  on the DIAMOND drive and", "     copy the .pmtiles file into it.", "",
                                  "3.  Eject the drive, come back here and press Y.")):
            self.text(24, 76 + i * 28, line, 15, INK, width=self.w - 48)
        self.footer("Y  Look again     B  Close")

    def draw_map(self):
        cx, cy = project(self.lon, self.lat, self.zoom)
        left, top = cx - self.w / 2 / SIZE, cy - self.h / 2 / SIZE
        limit = 1 << self.zoom
        self.wanted, labels, waiting = set(), [], False
        self.canvas.create_rectangle(0, 0, self.w, self.h, fill="#d5dadd", outline="")
        tiles = [(x, y) for x in range(math.floor(left), math.floor(left + self.w / SIZE) + 1)
                 for y in range(max(0, math.floor(top)), min(limit - 1, math.floor(top + self.h / SIZE)) + 1)]
        tiles.sort(key=lambda t: -math.dist((t[0] + .5, t[1] + .5), (cx, cy)))  # the center is requested last
        for x, y in tiles:
            key = (self.zoom, x % limit, y)
            self.wanted.add(key)
            sx, sy = round((x - left) * SIZE), round((y - top) * SIZE)
            if key not in self.cache:
                waiting = True
                if key not in self.pending:
                    self.pending.add(key)
                    self.jobs.put((self.library, key))
                continue
            self.cache.move_to_end(key)
            tile = self.cache[key]
            if tile is None:
                self.text(sx + SIZE // 2, sy + SIZE // 2, "Not in your maps", 14, "#7b868d", anchor="center")
                continue
            if key not in self.photos:
                self.photos[key] = tk.PhotoImage(master=self.win, data=tile[0], format="PPM")
            self.canvas.create_image(sx, sy, image=self.photos[key], anchor="nw")
            labels += [(rank, name, sx + fx * SIZE, sy + fy * SIZE, kind) for rank, name, fx, fy, kind in tile[1]]
        self.draw_labels(labels)
        x, y = self.w // 2, self.h // 2
        for color, width in (("#ffffff", 5), ("#c2412d", 2)):
            self.canvas.create_line(x - 9, y, x + 10, y, fill=color, width=width)
            self.canvas.create_line(x, y - 9, x, y + 10, fill=color, width=width)
        for name, lon, lat, _ in self.saved:
            px, py = project(lon, lat, self.zoom)
            px, py = (px - left) * SIZE, (py - top) * SIZE
            if 0 <= px <= self.w and 0 <= py <= self.h:
                self.canvas.create_polygon(px, py, px - 8, py - 17, px, py - 23, px + 8, py - 17, fill="#1f6f8b", outline="#ffffff", width=2)
        self.draw_scale()
        self.fill(0, 0, self.w, 30, PANEL)
        self.text(16, 15, "Loading…" if waiting else f"{abs(self.lat):.4f}° {'N' if self.lat >= 0 else 'S'}   "
                  f"{abs(self.lon):.4f}° {'E' if self.lon >= 0 else 'W'}   zoom {self.zoom}", 13, INK)
        self.text(self.w - 16, 15, "© OpenStreetMap  ·  Protomaps", 12, MUTED, anchor="e")
        self.footer("Pad  Move    L1/R1  Zoom    X  Search    Y  Maps    Start  Save place    B  Close")

    def draw_labels(self, labels):
        used = [(self.w // 2 - 12, self.h // 2 - 12, self.w // 2 + 12, self.h // 2 + 12),
                (0, self.h - 64, 210, self.h - 30)]
        shown = set()
        for rank, name, x, y, kind in sorted(labels)[:260]:
            px = 17 if kind == "country" else 15 if rank < 2 else 12
            face = self.face(px, rank < 2)
            name = name[:40]
            half, tall = face.measure(name) / 2 + 4, px * .75 + 2
            box = (x - half, y - tall, x + half, y + tall)
            if (name in shown and kind == "road") or box[0] < 0 or box[2] > self.w or box[1] < 30 or box[3] > self.h - 30 or \
                    any(box[0] < b[2] and box[2] > b[0] and box[1] < b[3] and box[3] > b[1] for b in used):
                continue
            used.append(box)
            shown.add(name)
            for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                self.canvas.create_text(x + dx, y + dy, text=name, fill="#ffffff", font=face)
            self.canvas.create_text(x, y, text=name, font=face,
                                    fill="#6b4a7a" if kind == "country" else "#5a6066" if rank >= 3 else "#22292e")

    def draw_scale(self):
        meters = 40075016.7 * math.cos(math.radians(self.lat)) / (SIZE << self.zoom)
        value = 10 ** math.floor(math.log10(meters * 130))
        value *= next(k for k in (5, 2, 1) if k * value <= meters * 130 or k == 1)
        size = value / meters
        y = self.h - 42
        self.fill(12, y - 16, size + 60, 24, "#f3efe6")
        self.canvas.create_line(18, y - 6, 18, y, 18 + size, y, 18 + size, y - 6, fill="#22292e", width=2)
        self.text(size + 24, y - 5, f"{value / 1000:g} km" if value >= 1000 else f"{value:g} m", 11, "#22292e")

    def rows(self, items):
        visible = (self.list_bottom - 52) // 38
        self.selected = max(0, min(self.selected, len(items) - 1))
        self.top = min(max(self.selected - visible + 1, self.top), self.selected)
        for j, (title, note) in enumerate(items[self.top:self.top + visible]):
            y, active = 52 + j * 38, j + self.top == self.selected
            self.fill(16, y, self.w - 32, 34, FOCUS if active else PANEL)
            if active:
                self.fill(16, y, 4, 34, ACCENT)
            self.text(32, y + 17, title, 15, INK, active, self.w - 230)
            self.text(self.w - 28, y + 17, note, 12, MUTED, width=160, anchor="e")

    def draw_search(self):
        self.fill(16, 8, self.w - 32, 36, PANEL)
        self.text(28, 26, (self.query or "Search for a place") + ("▏" if self.query else ""), 16, INK if self.query else MUTED)
        self.list_bottom = self.h - 34 - self.keyboard_height()
        if self.hits:
            self.rows([(h[0], h[5]) for h in self.hits])
        else:
            text = "Reading place names. The first time can take a while…" if self.indexing else \
                "No place found" if self.query else "Works offline, with the maps on this card"
            self.text(self.w // 2, (52 + self.list_bottom) // 2, text, 15, MUTED, anchor="center")
        self.draw_keyboard()
        self.footer("A  Type    X  Delete    L1/R1  Choose    Start  Go there    B  Back")

    def menu(self):
        items = [(f"★  {name}", "Saved place", ("place", i)) for i, (name, *_) in enumerate(self.saved)]
        for i, archive in enumerate(self.library.maps):
            size = archive.path.stat().st_size / 1e6
            items.append((archive.path.stem.replace("_", " "), f"zoom {archive.min}–{archive.max}  ·  {size:,.0f} MB", ("map", i)))
        return items

    def draw_menu(self):
        self.text(20, 26, "Maps and saved places", 20, INK, True)
        self.list_bottom = self.h - 34
        self.rows([item[:2] for item in self.menu()])
        self.footer("A  Show    X  Remove saved place    Y  Look for new maps    B  Back")

    # Input

    def key(self, event):
        key = event.keysym
        self.notice = ""
        if key == "Escape":
            if self.mode == "map" or not self.library.maps:
                return self.close()
            self.mode = "map"
        elif not self.library.maps:
            if key == "F2":
                self.rescan()
        elif self.mode == "map":
            self.key_map(key, event.char)
        elif self.mode == "search":
            self.key_search(key, event.char)
        else:
            self.key_menu(key)
        self.draw()

    def key_map(self, key, char):
        step = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}.get(key)
        if step:
            x, y = project(self.lon, self.lat, self.zoom)
            x, y = x + step[0] * .22, y + step[1] * .22
            limit = 1 << self.zoom
            self.lon, self.lat = unproject(x % limit, max(0, min(limit, y)), self.zoom)
        elif key in ("Next", "F1", "plus", "equal", "Prior", "minus"):
            direction = -1 if key in ("Prior", "minus") else 1
            self.zoom = max(0, min(self.library.max + 2, self.zoom + direction))
        elif key == "F3" or (char and char.isalpha()):
            self.mode, self.selected, self.top = "search", 0, 0
            if not self.places and not self.indexing:
                self.index()
            if key != "F3":
                self.query = char
                self.find()
        elif key == "F2":
            self.mode, self.selected, self.top = "menu", 0, 0
        elif key == "F4":
            name = f"{abs(self.lat):.4f}{'N' if self.lat >= 0 else 'S'} {abs(self.lon):.4f}{'E' if self.lon >= 0 else 'W'}"
            near = self.nearest()
            self.saved = [[near or name, self.lon, self.lat, self.zoom]] + self.saved[:49]
            self.notice = f"Saved {near or name}." if self.store() else "Saved until you close Maps. Private storage is unavailable."

    def nearest(self):
        """Name a saved place after the closest label near the center."""
        cx, cy = project(self.lon, self.lat, self.zoom)
        best = (.3, "")
        for (z, x, y), tile in self.cache.items():
            if z == self.zoom and tile:
                for _, name, fx, fy, _ in tile[1]:
                    best = min(best, (math.dist((x + fx, y + fy), (cx, cy)), name))
        return best[1]

    def key_search(self, key, char):
        if key in ("Prior", "Next"):
            self.selected = max(0, min(len(self.hits) - 1, self.selected + (1 if key == "Next" else -1)))
            return
        typed = self.pad_key(key)
        if typed == "send":
            if self.hits:
                _, _, self.lon, self.lat, _, kind = self.hits[self.selected]
                self.zoom = {"country": 5, "region": 7}.get(kind, min(13, self.library.max))
                self.mode = "map"
            return
        if typed == "delete":
            self.query = self.query[:-1]
        elif typed or (char and char.isprintable()):
            self.query = (self.query + (typed or char))[:60]
        else:
            return
        self.find()

    def find(self):
        text = plain(self.query.strip())
        self.selected = self.top = 0
        ranked = []
        for name, english, item in self.places if text else ():
            level = 0 if text in (name, english) else 1 if name.startswith(text) or english.startswith(text) else \
                2 if text in name or text in english else None
            if level is not None:
                ranked.append((level, -item[4], item[0], item))
        self.hits = [entry[-1] for entry in sorted(ranked, key=lambda e: e[:3])[:30]]

    def key_menu(self, key):
        items = self.menu()
        kind, index = items[self.selected][2]
        if key in ("Up", "Down", "Prior", "Next"):
            self.selected += {"Up": -1, "Down": 1, "Prior": -5, "Next": 5}[key]
        elif key in ("F1", "F4", "Return"):
            if kind == "map":
                self.show(self.library.maps[index])
            else:
                _, self.lon, self.lat, self.zoom = self.saved[index]
            self.mode = "map"
        elif key == "F3" and kind == "place":
            self.saved.pop(index)
            self.store()
        elif key == "F2":
            self.rescan()

    def rescan(self):
        self.library = Library(self.folders)
        self.cache.clear()
        self.photos.clear()
        self.pending.clear()
        self.places, self.hits = [], []
        self.fit()
        count = len(self.library.maps)
        self.notice = f"Cannot open {self.library.problems[0]}" if self.library.problems else \
            f"{count} map{'s' if count != 1 else ''} found."
        self.mode = "map"

    def close(self):
        self.store()
        self.closed = True
        self.jobs.put(None)
        self.win.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    window.title("Maps")
    window.attributes("-fullscreen", True)
    Maps(window)
    window.mainloop()
