# Diamond Retro games

A game library and player for the J36 Ultra. It includes no games and no BIOS files.

Folder names can be short, as in the table, or complete, such as `Nintendo - Game Boy Advance`.

| System | Folder names | Emulator |
| --- | --- | --- |
| Game Boy Advance | `gba` | mGBA, or gpSP for speed (press Y in the list). A game that does not start in one is tried in the other. |
| Game Boy, Color | `gb`, `gbc` | mGBA |
| NES / Famicom | `nes`, `fc` | FCEUmm |
| Super Nintendo | `snes`, `sfc` | Supafaust |
| Mega Drive, 32X, Master System, Game Gear | `md`, `32x`, `sms`, `gg` | PicoDrive |
| PlayStation | `ps1`, `psx` | PCSX ReARMed |
| Arcade, CPS, Neo Geo | `arcade`, `cps1`, `cps2`, `neogeo`, `fba` | FinalBurn Neo |
| PC Engine, Neo Geo Pocket, WonderSwan, Atari 2600 | `pce`, `ngp`, `ws`, `a2600` | Beetle, Stella |

PSP, Nintendo 64, Dreamcast, Amiga and C64 are not included yet.

## Before installing Diamond

The stock J36 keeps some games in internal storage, under `/system/etc/homegames`
and `/system/etc/onlinegames`. **Installing Diamond overwrites them.** Copy them first:

```sh
adb pull /system/etc/homegames
adb pull /system/etc/onlinegames
```

Copy the whole SD card to a computer as well.

## Add games

- **Keep the original game card.** A FAT or exFAT card is read as it is.
  Diamond offers to initialize such a card. Press **B** to decline.
  **Y erases the card.** Saves go to a `diamond-saves` folder on it.
- **Or use Diamond's own card.** Copy games to `roms/<system>` on the VIRTUA drive.
  AI chat, Maps and other apps that need private storage work best with this card.

Put BIOS files in `roms/bios`. Neo Geo games need `neogeo.zip`. PlayStation has a
built-in replacement, but some games need an original BIOS. Arcade files must match
the FinalBurn Neo version, so some sets from the stock system may not start.

## Controls

Hold **Start + Select** for the game menu: four save states, fast forward, picture
shape, restart and return to the library. In-game saves are written every ten seconds
and when you leave. They use the common `.srm` format.

The left stick works as the directional pad. Analog controls are not supported.

## Licenses

The player is under Diamond's license. Each core keeps its own, installed in
`licenses/` with a link to its exact source. **PicoDrive and FinalBurn Neo do not
allow commercial use.** Remove them from `CORES` in `build.py` before selling a
device or image that contains Diamond.
