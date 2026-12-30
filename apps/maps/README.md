# Diamond Maps

Offline maps for the J36 Ultra. Data comes from OpenStreetMap through
[Protomaps](https://docs.protomaps.com/basemaps/downloads). The app never uses the network.

## Add a region

1. On a computer, install the [pmtiles tool](https://github.com/protomaps/go-pmtiles/releases).
2. Find a recent build name at <https://maps.protomaps.com/builds>.
3. Cut out a region. `--bbox` is west, south, east, north in degrees.

   ```sh
   pmtiles extract https://build.protomaps.com/20261229.pmtiles malta.pmtiles --bbox=14.15,35.77,14.60,36.10 --maxzoom=14
   ```

4. Copy the file to a folder named `maps` on the DIAMOND drive, eject it and open **Maps**.

Add `--dry-run` to see the size first. Each extra zoom level roughly doubles it.
Use 14 for streets in a city or small region and 11 or 12 for a large country.
For an overview of the whole world, leave out `--bbox` and use `--maxzoom=5` (about 15 MB).
All maps on the card are shown together. FAT32 cards hold files up to 4 GB.

L1 and R1 zoom, X searches place names, Start saves a place and Y lists maps.
The first search reads the names in each map once, which can take a while.
There is no GPS position and no route planning.
