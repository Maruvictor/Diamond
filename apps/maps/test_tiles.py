# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
import contextlib
import gzip
import random
import struct
import tempfile
import unittest
from pathlib import Path

from tiles import Archive, Library, MapError, project, render, tile_id, unproject


def number(n):
    out = b""
    while n > 127:
        out, n = out + bytes([n & 127 | 128]), n >> 7
    return out + bytes([n])


def field(n, value):
    return number(n << 3) + number(value) if isinstance(value, int) else number(n << 3 | 2) + number(len(value)) + value


def layer(title, geometry, shape, **tags):
    keys, values = list(tags), list(tags.values())
    feature = field(2, b"".join(number(i) + number(i) for i in range(len(keys)))) + field(3, geometry) + field(4, b"".join(map(number, shape)))
    return field(3, field(1, title.encode()) + field(2, feature) + b"".join(field(3, k.encode()) for k in keys) +
                 b"".join(field(4, field(1, v.encode())) for v in values) + field(5, 4096))


def archive(path, tile):
    data = gzip.compress(tile)
    directory = gzip.compress(b"".join(map(number, (1, 0, 1, len(data), 1))))
    head = b"PMTiles\3" + struct.pack("<11Q", 127, len(directory), 0, 0, 0, 0, 127 + len(directory), len(data), 1, 1, 1)
    head += bytes((1, 2, 2, 1, 0, 0)) + struct.pack("<4i", -1800000000, -850000000, 1800000000, 850000000)
    path.write_bytes(head.ljust(127, b"\0") + directory + data)


class Tiles(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        square = [9, 0, 0, 26, 4096, 0, 0, 8192, 4095, 0, 15]
        archive(self.root / "a.pmtiles", layer("earth", 3, square) + layer("places", 1, [9, 4096, 4096], name="Málaga", kind="locality"))

    def test_ids_and_projection(self):
        self.assertEqual([tile_id(*t) for t in ((0, 0, 0), (1, 0, 0), (1, 0, 1), (1, 1, 1), (1, 1, 0), (2, 0, 0))], [0, 1, 2, 3, 4, 5])
        self.assertEqual(len({tile_id(3, x, y) for x in range(8) for y in range(8)}), 64)
        lon, lat = unproject(*project(14.5136, 35.899, 12), 12)
        self.assertAlmostEqual(lon, 14.5136, 6)
        self.assertAlmostEqual(lat, 35.899, 6)

    def test_draws_labels_and_enlarges_a_parent(self):
        library = Library([self.root])
        image, labels = library.draw(0, 0, 0)
        self.assertTrue(image.startswith(b"P6 512 512 255\n"))
        self.assertEqual((labels[0][1], labels[0][2:4]), ("Málaga", (.5, .5)))
        self.assertEqual(library.draw(1, 0, 0)[1], [])
        self.assertEqual(library.draw(1, 1, 1)[1][0][2:4], (0, 0))
        self.assertEqual(library.places(library.maps[0])[0][0], "Málaga")

    def test_damaged_files_are_reported(self):
        good = (self.root / "a.pmtiles").read_bytes()
        (self.root / "b.pmtiles").write_bytes(b"nothing")
        (self.root / "c.pmtiles").write_bytes(good[:-20])
        library = Library([self.root, self.root / "missing"])
        self.assertEqual(len(library.problems), 1)
        with self.assertRaises(MapError):
            Archive(self.root / "b.pmtiles")
        with self.assertRaises(MapError):
            library.maps[1].tile(0, 0, 0)

    def test_random_damage_never_raises_another_error(self):
        path = self.root / "a.pmtiles"
        good, chance = path.read_bytes(), random.Random(1)
        tile = Archive(path).tile(0, 0, 0)
        for _ in range(400):
            data = bytearray(tile)
            for _ in range(chance.choice((1, 2, 8))):
                data[chance.randrange(len(data))] = chance.randrange(256)
            with contextlib.suppress(MapError):
                render(bytes(data), 0)
            data = bytearray(good)
            data[chance.randrange(len(data))] ^= 1 << chance.randrange(8)
            path.write_bytes(data)
            with contextlib.suppress(MapError):
                Library([self.root]).draw(1, 1, 1)

    def test_a_damaged_map_does_not_hide_another(self):
        good = (self.root / "a.pmtiles").read_bytes()
        (self.root / "0.pmtiles").write_bytes(good[:-20])  # read first
        self.assertEqual(Library([self.root]).draw(0, 0, 0)[1][0][1], "Málaga")


if __name__ == "__main__":
    unittest.main()
