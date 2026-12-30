# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
"""Find games on the card and prepare them for the player."""
import functools
import lzma
import os
import re
import shutil
import subprocess
import zipfile
import zlib
from pathlib import Path
from typing import NamedTuple


class System(NamedTuple):
    name: str
    cores: tuple     # (file, label), best first
    kinds: tuple     # file endings that belong to this system only
    folders: tuple   # folder names, needed for shared endings such as .zip


SYSTEMS = {
    "gba": System("Game Boy Advance", (("mgba", "mGBA, accurate"), ("gpsp", "gpSP, fast")), ("gba", "agb"), ("gba", "gameboyadvance", "homegames")),
    "gbc": System("Game Boy Color", (("mgba", "mGBA"),), ("gbc", "cgb"), ("gbc", "gameboycolor")),
    "gb": System("Game Boy", (("mgba", "mGBA"),), ("gb", "sgb"), ("gb", "gameboy")),
    "nes": System("NES / Famicom", (("fceumm", "FCEUmm"),), ("nes", "fds", "unf", "unif"), ("nes", "fc", "famicom", "nintendoentertainmentsystem")),
    "snes": System("Super Nintendo", (("supafaust", "Supafaust"),), ("sfc", "smc", "fig", "swc"), ("snes", "sfc", "superfamicom", "supernintendo", "supernintendoentertainmentsystem")),
    "md": System("Mega Drive / Genesis", (("picodrive", "PicoDrive"),), ("md", "gen", "smd", "32x"), ("md", "genesis", "megadrive", "smd", "32x", "sega32x")),
    "sms": System("Master System", (("picodrive", "PicoDrive"),), ("sms",), ("sms", "mastersystem")),
    "gg": System("Game Gear", (("picodrive", "PicoDrive"),), ("gg",), ("gg", "gamegear")),
    "ps1": System("PlayStation", (("pcsx", "PCSX ReARMed"),), ("pbp", "ccd"), ("ps1", "psx", "ps", "psone", "playstation")),
    "arcade": System("Arcade", (("fbneo", "FinalBurn Neo"),), (), ("arcade", "fba", "fbneo", "fbn", "cps", "cps1", "cps2", "cps3", "neogeo", "neo-geo", "pgm", "mame", "fighting", "onlinegames")),
    "pce": System("PC Engine", (("pce", "Beetle PCE Fast"),), ("pce", "sgx"), ("pce", "pcengine", "tg16", "turbografx", "turbografx16")),
    "ngp": System("Neo Geo Pocket", (("ngp", "Beetle NeoPop"),), ("ngp", "ngc", "ngpc"), ("ngp", "ngpc", "neogeopocket")),
    "ws": System("WonderSwan", (("wswan", "Beetle Cygne"),), ("ws", "wsc"), ("ws", "wsc", "wonder", "wonderswan")),
    "a2600": System("Atari 2600", (("stella", "Stella"),), ("a26",), ("a2600", "atari2600", "2600")),
}
ENDINGS = {kind: key for key, system in SYSTEMS.items() for kind in system.kinds}
FOLDERS = {folder: key for key, system in SYSTEMS.items() for folder in system.folders}
PACKED = ("zip", "7z")
# These endings mean different things in different folders.
SHARED = {"ps1": ("cue", "chd", "img", "iso", "m3u"), "gba": ("bin",), "snes": ("bin",), "md": ("bin",), "a2600": ("bin",)}
ARCADE_PARTS = {"neogeo", "pgm", "qsound", "qsound_hle", "cps", "neocdz", "decocass", "isgsm", "midssio", "nmk004", "skns", "ym2608",
                "coleco", "msx", "spectrum", "namcoc69", "namcoc70", "namcoc75", "cchip", "bubsys", "hiscore", "fdsbios", "channelf"}
MAX_GAMES = 20000
MAX_UNPACKED = 72 << 20


class PlayError(Exception):
    pass


@functools.lru_cache(maxsize=512)
def folder_system(name):
    """Recognize "GBA", "gba-games" and "Nintendo - Game Boy Advance"."""
    words = re.findall(r"[a-z0-9]+", name.lower())
    joined = "".join(words)
    if joined in FOLDERS:
        return FOLDERS[joined]
    if re.search(r"playstation(2|3|4|5|portable|vita)", joined):
        return None
    # Prefer the longest name, so Game Boy Advance is not taken for Game Boy.
    long = max((f for f in FOLDERS if len(f) >= 6 and f in joined), key=len, default=None)
    if long:
        return FOLDERS[long]
    found = {FOLDERS[w] for w in words if w in FOLDERS}
    return found.pop() if len(found) == 1 else None


def system_of(path, folders):
    """Return the system for a file, from its ending or its closest known folder."""
    kind = path.suffix[1:].lower()
    if kind in ENDINGS:
        return ENDINGS[kind]
    here = next((s for s in map(folder_system, reversed(folders)) if s), None)
    if here == "arcade":
        return here if kind in PACKED and path.stem.lower() not in ARCADE_PARTS else None
    if here and ((kind in PACKED and here != "ps1") or kind in SHARED.get(here, ())):
        return here
    return None


def title(path):
    text = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", path.stem).replace("_", " ").strip()
    return text or path.stem


def scan(roots, stopped=lambda: False):
    """Return {system: [path]}. Links and hidden folders are skipped."""
    found, count, seen = {}, 0, set()
    for root in roots:
        for folder, folders, files in os.walk(root):
            if stopped():
                return {}
            relative = Path(folder).relative_to(root).parts
            folders[:] = sorted(f for f in folders if not f.startswith((".", "$")) and f.lower() not in ("android", "system volume information"))
            if len(relative) >= 5:
                folders.clear()
            for name in files:
                path = Path(folder, name)
                if name.startswith(".") or path.is_symlink():
                    continue
                key = system_of(path, (Path(root).name, *relative))
                mark = (key, name.lower())
                if key and mark not in seen:
                    seen.add(mark)
                    found.setdefault(key, []).append(path)
                    count += 1
                if count >= MAX_GAMES:
                    break
    for key, paths in found.items():
        # A disc image listed by a .cue file is one game, not two.
        if key == "ps1":
            sheets = {p.with_suffix("") for p in paths if p.suffix.lower() in (".cue", ".m3u", ".ccd")}
            paths[:] = [p for p in paths if p.suffix.lower() not in (".img", ".iso", ".bin") or p.with_suffix("") not in sheets]
        paths.sort(key=lambda p: title(p).casefold())
    return {key: found[key] for key in SYSTEMS if key in found}


def unpack(path, system, target):
    """Unpack the one game inside an archive into temporary storage."""
    target = Path(target)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    kinds = SYSTEMS[system].kinds + SHARED.get(system, ())

    def fits(name):
        return Path(name).suffix[1:].lower() in kinds
    try:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                items = [i for i in archive.infolist() if fits(i.filename) and i.file_size <= MAX_UNPACKED]
                if not items:
                    raise PlayError("No game was found in this archive.")
                item = max(items, key=lambda i: i.file_size)
                out = target / ("game" + Path(item.filename).suffix.lower())
                with archive.open(item) as source, open(out, "wb") as file:
                    left = MAX_UNPACKED
                    while chunk := source.read(1 << 16):
                        left -= len(chunk)
                        if left < 0:
                            raise PlayError("This archive is too large.")
                        file.write(chunk)
                return out
        listing = subprocess.run(["/usr/bin/7zz", "l", "-ba", "-slt", "--", str(path)], capture_output=True, text=True, timeout=60)
        items = re.findall(r"^Path = (.+)\n(?:.*\n)*?Size = (\d+)", listing.stdout, re.M)
        items = [(int(size), name) for name, size in items if fits(name) and int(size) <= MAX_UNPACKED]
        if not items:
            raise PlayError("No game was found in this archive.")
        name = max(items)[1]
        out = target / ("game" + Path(name).suffix.lower())
        with open(out, "wb") as file:
            done = subprocess.run(["/usr/bin/7zz", "x", "-so", "-spd", "--", str(path), name], stdout=file, stderr=subprocess.DEVNULL, timeout=120)
        if done.returncode or not out.stat().st_size:
            raise PlayError("This archive could not be opened.")
        return out
    except (EOFError, OSError, RuntimeError, ValueError, lzma.LZMAError, subprocess.SubprocessError, zipfile.BadZipFile, zlib.error):
        raise PlayError("This archive could not be opened.") from None


def plausible(path, system, unpacked):
    """Tell a game that one emulator dislikes from a damaged file."""
    if system != "gba":
        return True
    try:
        source = path if path.suffix[1:].lower() not in PACKED else next(Path(unpacked).glob("game.*"))
        with open(source, "rb") as file:
            head = file.read(1024)
    except (OSError, StopIteration):
        return False
    return len(head) == 1024 and head[3] == 0xEA  # every cartridge starts with an ARM branch


def save_name(path):
    """Match the common .srm naming, so existing saves can be copied over."""
    return re.sub(r"[/\x00-\x1f]", "_", path.stem)[:120] or "game"


def bios_folder(roots, spare):
    for root in roots:
        try:
            for entry in sorted(Path(root).iterdir()):
                if entry.is_dir() and entry.name.lower() in ("bios", "system"):
                    return entry
        except OSError:
            continue
    return Path(spare)
