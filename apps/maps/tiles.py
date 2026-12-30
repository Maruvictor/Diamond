# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
"""Read PMTiles v3 archives and draw their vector tiles. No network access."""
import functools
import gzip
import math
import struct
import zlib
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 512          # one map tile on screen
MAX_TILE = 8 << 20  # unpacked bytes
COLORS = {"land": "#f3efe6", "water": "#a9cfe0", "green": "#cfe2b8", "wood": "#b9d6a4", "urban": "#e9e3d8",
          "sand": "#efe3bd", "ice": "#f8fbfc", "building": "#dbd0c0"}
KINDS = {"park": "green", "grassland": "green", "grass": "green", "farmland": "green", "golf_course": "green", "garden": "green",
         "pitch": "green", "playground": "green", "recreation_ground": "green", "nature_reserve": "green", "cemetery": "green",
         "village_green": "green", "scrub": "green", "meadow": "green", "national_park": "green", "protected_area": "green",
         "forest": "wood", "wood": "wood", "beach": "sand", "sand": "sand", "barren": "sand", "glacier": "ice",
         "urban_area": "urban", "residential": "urban", "industrial": "urban", "commercial": "urban"}
# kind: (casing, fill, width at zoom 14)
ROADS = {"path": (None, "#c8b79c", 1.2), "other": (None, "#cfc6b8", 1.4), "rail": (None, "#8d8d95", 1.6),
         "ferry": (None, "#7fb0c6", 1.4), "minor_road": ("#cfc6b8", "#ffffff", 4.5),
         "major_road": ("#d9b45f", "#ffe49a", 7), "highway": ("#cf7f4a", "#ffb877", 9)}


class MapError(Exception):
    pass


def checked(function):
    """Report any damage in a map file as a MapError."""
    @functools.wraps(function)
    def call(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (ArithmeticError, AttributeError, EOFError, LookupError, OSError, TypeError, ValueError, struct.error, zlib.error) as error:
            raise MapError("the map file is damaged") from error
    return call


def varint(data, at):
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, at
        shift += 7
        if shift > 63:
            raise ValueError("varint")


def varints(data):
    out, at = [], 0
    while at < len(data):
        value, at = varint(data, at)
        out.append(value)
    return out


def tile_id(z, x, y):
    base = ((1 << (2 * z)) - 1) // 3
    d, s = 0, (1 << z) >> 1
    while s:
        rx, ry = int(bool(x & s)), int(bool(y & s))
        d += s * s * ((3 * rx) ^ ry)
        if not ry:
            if rx:
                x, y = s - 1 - (x & (s - 1)), s - 1 - (y & (s - 1))
            x, y = y, x
        s >>= 1
    return base + d


def unzip(data, limit=MAX_TILE):
    import io
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
        out = stream.read(limit + 1)
    if len(out) > limit:
        raise ValueError("tile too large")
    return out


class Archive:
    def __init__(self, path):
        self.path = Path(path)
        self.file = open(path, "rb")
        head = self.file.read(127)
        if len(head) != 127 or head[:7] != b"PMTiles" or head[7] != 3:
            self.file.close()
            raise MapError("not a PMTiles 3 file")
        (self.root, self.root_size, _, _, self.leaves, _, self.data, _, _, _, _) = struct.unpack("<11Q", head[8:96])
        self.internal, self.packed, kind, self.min, self.max = head[97:102]
        box = struct.unpack("<4i", head[102:118])
        self.box = tuple(v / 1e7 for v in box)  # west, south, east, north
        if kind != 1 or self.internal not in (1, 2) or self.packed not in (1, 2) or self.max > 20:
            self.file.close()
            raise MapError("this map type is not supported")
        self.directory = functools.lru_cache(maxsize=24)(self._directory)

    def _read(self, offset, size):
        self.file.seek(offset)
        data = self.file.read(size)
        if len(data) != size:
            raise MapError("the map file is incomplete")
        return data

    def _directory(self, offset, size):
        data = self._read(offset, min(size, MAX_TILE))
        values = varints(unzip(data) if self.internal == 2 else data)
        n = values[0]
        ids, runs, sizes, spots = (values[1 + i * n:1 + (i + 1) * n] for i in range(4))
        entries, last = [], 0
        for i in range(n):
            last += ids[i]
            spot = spots[i] - 1 if spots[i] else entries[-1][3] + entries[-1][2]
            entries.append((last, runs[i], sizes[i], spot))
        return entries

    @checked
    def tile(self, z, x, y):
        if not self.min <= z <= self.max:
            return None
        wanted = tile_id(z, x, y)
        offset, size = self.root, self.root_size
        for _ in range(4):
            entries = self.directory(offset, size)
            lo, hi = 0, len(entries)
            while lo < hi:
                mid = (lo + hi) // 2
                lo, hi = (mid + 1, hi) if entries[mid][0] <= wanted else (lo, mid)
            if not lo:
                return None
            start, run, size, spot = entries[lo - 1]
            if run:
                if wanted >= start + run:
                    return None
                data = self._read(self.data + spot, min(size, MAX_TILE))
                return unzip(data) if self.packed == 2 else data
            offset = self.leaves + spot
        return None


def fields(data):
    at = 0
    while at < len(data):
        tag, at = varint(data, at)
        wire = tag & 7
        if wire == 0:
            value, at = varint(data, at)
        elif wire == 2:
            size, at = varint(data, at)
            value, at = data[at:at + size], at + size
        elif wire in (1, 5):
            size = 8 if wire == 1 else 4
            value, at = data[at:at + size], at + size
        else:
            raise ValueError("wire type")
        yield tag >> 3, value


def _value(data):
    for number, value in fields(data):
        if number == 1:
            return value.decode("utf-8", "replace")
        if number == 2:
            return struct.unpack("<f", value)[0]
        if number == 3:
            return struct.unpack("<d", value)[0]
        if number == 6:
            return (value >> 1) ^ -(value & 1)
        return value
    return None


def geometry(numbers):
    """Turn MVT commands into rings or lines of integer points."""
    parts, current, x, y, i, n = [], [], 0, 0, 0, len(numbers)
    while i < n:
        command, count = numbers[i] & 7, numbers[i] >> 3
        i += 1
        if command == 7:
            continue
        for _ in range(count):
            if i + 1 >= n:
                break
            a, b = numbers[i], numbers[i + 1]
            i += 2
            x += (a >> 1) ^ -(a & 1)
            y += (b >> 1) ^ -(b & 1)
            if max(abs(x), abs(y)) > 1 << 17:  # far outside every tile
                raise ValueError("coordinates")
            if command == 1:
                current = [(x, y)]
                parts.append(current)
            else:
                current.append((x, y))
    return parts


@checked
def decode(data, names):
    """Return {layer: [(type, properties, parts)]} for the requested layers."""
    layers = {}
    for number, layer in fields(data):
        if number != 3:
            continue
        name, extent, features, keys, values = "", 4096, [], [], []
        for n, value in fields(layer):
            if n == 1:
                name = value.decode("utf-8", "replace")
                if name not in names:
                    break
            elif n == 2:
                features.append(value)
            elif n == 3:
                keys.append(value.decode("utf-8", "replace"))
            elif n == 4:
                values.append(value)
            elif n == 5:
                extent = value
        if name not in names:
            continue
        cache, out = {}, []
        for feature in features:
            kind, tags, shape = 0, (), b""
            for n, value in fields(feature):
                if n == 2:
                    tags = varints(value)
                elif n == 3:
                    kind = value
                elif n == 4:
                    shape = value
            properties = {}
            for k, v in zip(tags[::2], tags[1::2]):
                if v not in cache:
                    cache[v] = _value(values[v])
                properties[keys[k]] = cache[v]
            out.append((kind, properties, geometry(varints(shape))))
        layers[name] = (extent, out)
    return layers


def area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))



@checked
def render(data, zoom, crop=(0, 0, 1)):
    """Draw one tile. crop=(column, row, divisions) enlarges part of a parent tile."""
    column, row, divisions = crop
    scale2 = 2
    side = SIZE * scale2
    image = Image.new("RGB", (side, side), COLORS["water"])
    draw = ImageDraw.Draw(image)
    layers = decode(data, {"earth", "landcover", "landuse", "water", "roads", "buildings", "boundaries", "places", "pois"})

    def place(extent):
        k = side * divisions / extent
        ox, oy = column * side, row * side
        return lambda part: [(px * k - ox, py * k - oy) for px, py in part]

    def visible(points, margin=40):
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return max(xs) > -margin and min(xs) < side + margin and max(ys) > -margin and min(ys) < side + margin

    def polygons(name, color):
        extent, features = layers.get(name, (4096, ()))
        move = place(extent)
        for kind, props, parts in features:
            fill = color(props)
            if kind != 3 or not fill:
                continue
            groups = []
            for ring in parts:
                if len(ring) < 3:
                    continue
                if area(ring) > 0 or not groups:
                    groups.append([ring])
                else:
                    groups[-1].append(ring)
            for outer, *holes in groups:
                points = move(outer)
                if not visible(points):
                    continue
                if not holes:
                    draw.polygon(points, fill=fill)
                    continue
                mask = Image.new("1", (side, side))
                pen = ImageDraw.Draw(mask)
                pen.polygon(points, fill=1)
                for hole in holes:
                    pen.polygon(move(hole), fill=0)
                image.paste(fill, (0, 0, side, side), mask)

    def tint(props):
        return COLORS.get(KINDS.get(props.get("kind"), ""))

    polygons("earth", lambda p: COLORS["land"])
    polygons("landcover", tint)
    polygons("landuse", tint)
    polygons("water", lambda p: COLORS["water"])
    if zoom >= 14:
        polygons("buildings", lambda p: COLORS["building"])
    labels = []
    extent, features = layers.get("water", (4096, ()))
    move = place(extent)
    for kind, props, parts in features:
        if kind == 2 and zoom >= 9:
            for part in parts:
                if len(part) > 1:
                    draw.line(move(part), fill=COLORS["water"], width=max(1, int(scale2 * (zoom - 8) * .5)), joint="curve")
    extent, features = layers.get("roads", (4096, ()))
    move = place(extent)
    grow = scale2 * 1.45 ** (zoom - 14)
    lines = []
    for kind, props, parts in features:
        style = ROADS.get(props.get("kind"))
        if kind != 2 or not style or (style[2] < 2 and zoom < 12):
            continue
        for part in parts:
            points = move(part)
            if len(points) > 1 and visible(points):
                lines.append((style, points))
                name = props.get("name")
                if name and zoom >= 14 and style[2] > 4:
                    length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
                    if length > 200:
                        mid = points[len(points) // 2]
                        labels.append((3 if style[2] > 5 else 4, name, mid[0] / side, mid[1] / side, "road"))
    lines.sort(key=lambda item: item[0][2])
    for (casing, _, width), points in lines:
        if casing and width * grow > 3:
            draw.line(points, fill=casing, width=int(width * grow + 2 * scale2), joint="curve")
    for (casing, fill, width), points in lines:
        thin = width * grow <= 3
        draw.line(points, fill=casing if casing and thin else fill, width=max(scale2 if casing else 1, int(width * grow)), joint="curve")
    extent, features = layers.get("boundaries", (4096, ()))
    move = place(extent)
    for kind, props, parts in features:
        country = props.get("kind") == "country"
        if kind == 2 and (country or zoom >= 5):
            for part in parts:
                if len(part) > 1:
                    draw.line(move(part), fill="#9a7fa8" if country else "#c4b7cc", width=scale2 * (2 if country else 1))
    for name in ("places", "pois"):
        extent, features = layers.get(name, (4096, ()))
        for kind, props, parts in features:
            title = props.get("name:en") if zoom < 7 else props.get("name")
            title = title or props.get("name")
            if kind != 1 or not title or not parts or (name == "pois" and zoom < 15):
                continue
            px, py = parts[0][0]
            fx, fy = px / extent * divisions - column, py / extent * divisions - row
            if not (0 <= fx < 1 and 0 <= fy < 1):
                continue
            if name == "pois":
                rank = 5
            else:
                rank = {"country": 0, "region": 2, "locality": 1}.get(props.get("kind"), 3)
                rank += .9 - min(18, float(props.get("population_rank") or 0)) / 20
            labels.append((rank, str(title), fx, fy, props.get("kind") if name == "places" else "poi"))
    image = image.reduce(scale2)
    return b"P6 %d %d 255\n" % image.size + image.tobytes(), labels


class Library:
    """Every map on the card, used together. The most detailed tile wins."""
    def __init__(self, folders):
        self.maps, self.problems = [], []
        seen = set()
        for folder in folders:
            try:
                paths = sorted(Path(folder).glob("*.pmtiles"))
            except OSError:
                continue
            for path in paths:
                if path.name in seen or path.name.startswith("."):
                    continue
                try:
                    self.maps.append(Archive(path))
                    seen.add(path.name)
                except (OSError, MapError, struct.error) as error:
                    self.problems.append(f"{path.name}: {error}")
        self.max = max((m.max for m in self.maps), default=0)
        self.min = 0

    def draw(self, z, x, y):
        """Return (image, labels), or None where no map covers the tile."""
        damage = None
        for up in range(z + 1):
            zoom, px, py = z - up, x >> up, y >> up
            if up > 9:
                break
            for archive in self.maps:
                try:
                    data = archive.tile(zoom, px, py)
                    if data:
                        return render(data, z, (x - (px << up), y - (py << up), 1 << up))
                except MapError as error:  # another map may cover this tile
                    damage = error
        if damage:
            raise damage
        return None

    def places(self, archive, stopped=lambda: False):
        """Collect named places for offline search."""
        west, south, east, north = archive.box
        found = {}
        for z in sorted({min(archive.max, z) for z in (4, 7, 10, 12) if z >= archive.min} or {archive.max}):
            x0, y0 = project(west, north, z)
            x1, y1 = project(east, south, z)
            limit = (1 << z) - 1
            for x in range(max(0, int(x0)), min(limit, int(x1)) + 1):
                for y in range(max(0, int(y0)), min(limit, int(y1)) + 1):
                    if stopped():
                        return []
                    try:
                        self._places(archive, z, x, y, found)
                    except MapError:
                        continue
        return list(found.values())

    @staticmethod
    @checked
    def _places(archive, z, x, y, found):
        data = archive.tile(z, x, y)
        extent, features = decode(data or b"", {"places"}).get("places", (4096, ()))
        for kind, props, parts in features:
            name = props.get("name")
            if kind != 1 or not isinstance(name, str) or not name or not parts:
                continue
            lon, lat = unproject(x + parts[0][0][0] / extent, y + parts[0][0][1] / extent, z)
            rank = float(props.get("population_rank") or 0) + (20 if props.get("kind") == "country" else 0)
            key = (name, round(lon, 1), round(lat, 1))
            if key not in found:
                found[key] = [name, str(props.get("name:en") or ""), round(lon, 5), round(lat, 5), rank, str(props.get("kind") or "")]


def project(lon, lat, z):
    lat = max(-85.05, min(85.05, lat))
    n = 1 << z
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def unproject(x, y, z):
    n = 1 << z
    return x / n * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
