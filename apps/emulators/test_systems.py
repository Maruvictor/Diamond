# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
import contextlib
import random
import tempfile
import unittest
import zipfile
from pathlib import Path

from systems import PlayError, bios_folder, folder_system, plausible, save_name, scan, system_of, title, unpack


class Systems(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def put(self, name, data=b"x"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_endings_and_folders(self):
        cases = {("a.gba", ()): "gba", ("a.SFC", ("GBA",)): "snes", ("a.zip", ("Roms", "GBA")): "gba", ("a.zip", ("FC",)): "nes",
                 ("a.zip", ("misc",)): None, ("a.bin", ("md",)): "md", ("a.bin", ("gba-games",)): "gba", ("a.bin", ()): None, ("a.bin", ("ps1",)): None, ("a.cue", ("PSX", "Game")): "ps1",
                 ("a.zip", ("ps1",)): None, ("kof97.zip", ("onlinegames", "fighting", "kof97")): "arcade",
                 ("neogeo.zip", ("onlinegames", "bios")): None, ("a.png", ("gba",)): None}
        for (name, folders), system in cases.items():
            self.assertEqual(system_of(Path(name), folders), system, (name, folders))

    def test_folder_names(self):
        names = {"GBA": "gba", "gba-games": "gba", "Nintendo - Game Boy Advance": "gba", "Nintendo - Game Boy": "gb", "Game Boy Color (GBC)": "gbc",
                 "Super Nintendo Entertainment System": "snes", "Nintendo Entertainment System": "nes", "Sega - Mega Drive - Genesis": "md",
                 "Sony PlayStation": "ps1", "PlayStation 2": None, "PlayStation Portable": None, "Neo Geo Pocket Color": "ngp", "NEO-GEO": "arcade",
                 "GB and GBC": None, "Music": None, "Homebrew": None, "": None}
        self.assertEqual({n: folder_system(n) for n in names}, names)

    def test_scan(self):
        for name in ("roms/gba/Zoo (USA) [!].gba", "roms/gba/art_tale.gba", "roms/ps1/Race/Race.cue", "roms/ps1/Race/Race.bin", "roms/ps1/Solo.chd",
                     "roms/ps1/Race/Race.img", "roms/.trash/a.gba", "Android/b.gba", "roms/bios/neogeo.zip", "arcade/kof97.zip"):
            self.put(name)
        (self.root / "link.gba").symlink_to(self.root / "roms/gba/art_tale.gba")
        games = scan([self.root])
        self.assertEqual({k: [title(p) for p in v] for k, v in games.items()},
                         {"gba": ["art tale", "Zoo"], "ps1": ["Race", "Solo"], "arcade": ["kof97"]})
        self.assertEqual(bios_folder([self.root / "roms"], "/spare").name, "bios")
        self.assertEqual(bios_folder([self.root / "none"], "/spare"), Path("/spare"))
        self.assertEqual(save_name(Path("Zoo (USA) [!].gba")), "Zoo (USA) [!]")

    def test_archives(self):
        path = self.root / "game.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("readme.txt", "hello")
            archive.writestr("../../evil.gba", b"game data")
        out = unpack(path, "gba", self.root / "work")
        self.assertEqual((out.name, out.parent, out.read_bytes()), ("game.gba", self.root / "work", b"game data"))
        self.assertFalse((self.root.parent / "evil.gba").exists())
        self.assertFalse(plausible(path, "gba", out.parent))
        self.assertTrue(plausible(self.put("real.gba", b"\0\0\0\xea" + bytes(2000)), "gba", out.parent))
        self.assertFalse(plausible(self.root / "missing.gba", "gba", out.parent))
        for bad in (self.put("broken.zip"), path):
            with self.assertRaises(PlayError):
                unpack(bad, "snes", self.root / "work")
        good, chance = path.read_bytes(), random.Random(1)
        for _ in range(600):
            data = bytearray(good)
            data[chance.randrange(len(data))] = chance.randrange(256)
            path.write_bytes(data)
            with contextlib.suppress(PlayError):
                unpack(path, "gba", self.root / "work")


if __name__ == "__main__":
    unittest.main()
