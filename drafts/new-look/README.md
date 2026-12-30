# New look, draft

A clickable draft of a new interface for the J36 Ultra. **It is not part of the firmware.**
No build uses this folder, and nothing in `device/` or `apps/` depends on it.

Open `index.html` in a browser. Use the pad on the page, or the arrow keys and
`A`, `B`, `X`, `Y`, `L`, `R` and `S` (Start). All content is sample data and nothing is saved.

## The idea

The look follows the [board game library](../../apps/boardgames/README.md) by @maru_concepts.

- Black on white or white on black, one typeface and 2 px lines.
- The selection is solid. Pieces are circles and paths are lines, also in the drawings.
- Home is one board with all 14 tiles, so no tile is more than four steps away.
- **X** continues the last game or place directly from Home.
- Lists are on the left and a preview is on the right.
- The card message keeps your games by default. Erasing needs **Y** held for three seconds.
- **Maps keep the colors of OpenStreetMap** in both appearances.

## Drawn so far

Home, Retro games, game menu, card message, AI chat, keyboard, Web, Maps, Storage and Settings.
Virtua, NeoGeo, Xbox, Media, Books, Camera, Vault and the open web page are not drawn yet.

## Before this can become the real interface

- Home and Settings are drawn by the Rust dashboard, the other screens by the apps in `apps/`. Each needs its own change.
- Every label needs a translation in all dashboard languages, and must fit.
- The typeface here covers Latin letters only. Other scripts need a second font.
- In a game, **Start + Select** opens the menu on the device. The draft uses Start alone.
- Speed and legibility need a check on the real screen.

## Credits

- Typeface: Familjen Grotesk, SIL Open Font License 1.1 (`assets/OFL.txt`)
- Map data: © OpenStreetMap contributors, Open Database License, prepared by Protomaps
- Game pictures: Thwaite and Concentration Room © Damian Yerrick (GPL 3.0), Blast Arena Advance © Mathew Carr (MIT), Horizontal Shooter by undisbeliever (CC0)
