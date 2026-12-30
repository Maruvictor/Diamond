# Diamond for the J36 Ultra

![A drawing of the J36 Ultra with the Diamond Home screen, next to five app screens (Retro games, Board games, AI chat, Web and Maps) and the four buttons on the back](docs/images/j36/overview.webp)

**Work in progress.** This is a hobby project to tinker with the **J36 Ultra** (MediaTek MT6592, 1 GB of memory) and to expand what it can do over time. Expect unfinished parts, changes and rough edges. It is not a Microsoft product.

[Why this exists](#why-this-exists) · [Where it stands](#where-it-stands) · [The new look](#the-new-look) · [What it can do](#what-it-can-do) · [Install](#install) · [What was tested](#what-was-tested) · [The original project](#the-original-project)

> [!WARNING]
> **The new parts have not run on a real J36 yet.** They were tested on ARM Linux in an emulator. Installing Diamond overwrites the stock system and its games. Make the backups in step 1 before you write anything to the device.

## Why this exists

The J36 Ultra comes with retro games, but it is also a small computer with a screen, buttons and Wi-Fi. This fork explores what else it can become: a library of board games, a map that works without a connection, a place for notes, and a pocket device for AI agents.

It builds on [Diamond](https://github.com/Cybertwip/Diamond), a lightweight Linux system for handhelds and tablets by Cybertwip.

## Where it stands

| Part | State | What it is |
| --- | --- | --- |
| [Retro games](#retro-games) | Built, not tried on a device | A library and player for 16 systems |
| [Board games](#board-games) | Built, not tried on a device | 90 traditional games, offline |
| [Offline maps](#maps) | Built, not tried on a device | Maps of the regions you choose |
| [AI chat](#ai-chat) | Built, not tried on a device | Claude, Mistral and others, with your own keys |
| [Web](#web) | Built, not tried on a device | A browser for the stick and buttons |
| [New look](#the-new-look) | Clickable draft | A simpler interface, inspired by the board games |
| Agentic support | Planned | An assistant that carries out tasks on the device, not only chats |
| Obsidian | Planned | Reading and writing the notes in an Obsidian vault |
| Nintendo 64 and PSP | Idea | Emulators for both, as far as the chip allows |

The code is on the [`j36-tiles` branch](https://github.com/Maruvictor/Diamond/tree/j36-tiles). The first complete firmware with these parts was built on December 30, 2026. **It has not been tried on a J36 yet.** Planned parts can change.

## The new look

<p align="center"><img src="docs/images/j36/new-look.webp" width="640" alt="An animation of the drafted interface: a Home board with fourteen tiles, the game library, the game menu, a map of Valletta, AI chat, and settings that switch to a dark appearance"></p>

This is a draft of a new interface, inspired by the board game library. It is black and white with one typeface, and the drawings are made of lines and pieces, like the boards. Home shows all 14 tiles at once, and maps keep the colors of OpenStreetMap.

**It is not part of the firmware yet.** To try it, download the [`drafts/new-look` folder](https://github.com/Maruvictor/Diamond/tree/j36-tiles/drafts/new-look) and open `index.html` in a browser. The names, numbers and chat text in it are samples.

## What it can do

These are the parts that exist today, in Diamond's current look.

<p align="center"><img src="docs/images/j36/home.webp" width="480" alt="The five new tiles turn on the Diamond Home screen"></p>

### Retro games

![The game library, a Game Boy Advance game and the game menu with save states](docs/images/j36/retro-games.webp)

The library finds games on your card and sorts them by system. It reads the FAT32 or exFAT card from the stock system without changing your games. Saves go to one new folder, `diamond-saves`.

- **Systems:** Game Boy, Game Boy Color, Game Boy Advance, NES, Super Nintendo, Mega Drive, 32X, Master System, Game Gear, PlayStation, arcade, Neo Geo, PC Engine, Neo Geo Pocket, WonderSwan and Atari 2600.
- **In a game:** hold **Start + Select** for four save states, fast forward, picture shape and restart.
- **Game Boy Advance:** choose an accurate or a fast emulator. If a game does not start in one, the player tries the other and remembers it.
- **Not included:** games, BIOS files, and emulators for PSP and Nintendo 64.

[Folders, BIOS files and controls](https://github.com/Maruvictor/Diamond/blob/j36-tiles/apps/emulators/README.md)

### Board games

![The board list, the world map and a game of Nine Men's Morris](docs/images/j36/board-games.webp)

90 traditional games by [@maru_concepts](https://www.instagram.com/maru_concepts/), offline. Browse by board or on the world map. You can play 82 of them on screen, and the other eight come with step-by-step instructions.

[Controls](https://github.com/Maruvictor/Diamond/blob/j36-tiles/apps/boardgames/README.md)

### AI chat

![The list of AI services and a sample chat with a local test server](docs/images/j36/ai-chat.webp)

Text chats with Claude, Mistral, ChatGPT, Gemini, Grok, OpenRouter or your own server. You need an API key for each service. A chat subscription usually does not include one.

[Add your keys](https://github.com/Maruvictor/Diamond/blob/j36-tiles/apps/assistant/README.md)

### Web

![The browser start page and its menu](docs/images/j36/web.webp)

A browser with an on-screen pointer, bookmarks and a keyboard. Pages run in WebKit's sandbox. Heavy pages can run out of memory on this device.

[Controls](https://github.com/Maruvictor/Diamond/blob/j36-tiles/apps/browser/README.md)

### Maps

![Two map views of Valletta, one with street names](docs/images/j36/maps.webp)

Offline maps with place search and saved places. You choose the regions and copy them to the card. There is no GPS position and no route planning.

[Prepare a region](https://github.com/Maruvictor/Diamond/blob/j36-tiles/apps/maps/README.md)

### Already in Diamond

**Virtua** runs Android apps, some 32-bit Windows programs and Linux games. Home also has tiles for media, books, storage, a password vault, Xbox streaming, camera and settings. [See the original tour](#the-original-project).

## Install

![Six steps: back up, check the device, get the files, try a dry run, install, start and set up](docs/images/j36/install.webp)

> [!NOTE]
> The firmware builds, but nobody has installed it on a J36 yet. Follow these steps only if you have a complete backup and can accept that something goes wrong.

These steps are for a Mac. The [build and flash guide](docs/build-and-flash.md) covers Windows, Linux and problems in more detail.

You need a J36 Ultra with at least half its battery, a USB **data** cable, a free GitHub account and the device tools:

```sh
brew install android-platform-tools libusb
```

### 1. Back up

Turn on USB debugging in Android's developer options, connect the device and copy the preinstalled games:

```sh
mkdir -p ~/j36-backup && cd ~/j36-backup
adb pull /system/etc/homegames
adb pull /system/etc/onlinegames
```

Then put the SD card in your Mac and copy everything on it, including hidden files.

Look for the stock firmware of your exact board as well, and keep it. The flash tool saves only the original bootloader. **Without the stock firmware you may not be able to go back.**

### 2. Check the device

```sh
adb shell cat /proc/partitions
```

Find the line that ends in `mmcblk0`. The known 4 GB model shows **3817472** blocks. If your number is different, stop here and keep the full output. The storage layout of your model has to be checked first. Do not force the installation.

### 3. Get the files

1. Fork this repository on GitHub, or use this one if it is yours. Keep it public, because the build runs only in public repositories.
2. Open **Actions**, enable workflows, then choose **Nightly firmware → Run workflow** and the branch **`j36-tiles`**. A build takes three to four hours.
3. When it finishes, download three artifacts **from the same run**. GitHub keeps them for one day.
4. Clone your repository, switch to the `j36-tiles` branch and unpack the artifacts into it:

| Artifact | Folder in the project |
| --- | --- |
| `boot-j36-ultra-arm32` | `build/package/arm/j36-ultra/` |
| `apps-arm32` | `build/package/arm/` |
| `tools-macos` | `build/package/tools/macos/` |

If `tools-macos` is missing, GitHub had no free Mac for that part. Open the run and choose **Re-run jobs → Re-run failed jobs**, or build the tool on your own Mac in the project folder:

```sh
brew install go libusb pkg-config llvm lld
make tools PLATFORM=macos
```

To build on your own computer instead, follow the [build guide](docs/build-and-flash.md).

### 4. Try a dry run

Run this in the project folder. It checks the files and does not touch the device.

```sh
chmod +x build/package/tools/macos/flash
build/package/tools/macos/flash j36-ultra --dry-run
```

Continue only if it reports no errors.

### 5. Install

> [!CAUTION]
> This overwrites the stock system and can erase all Android data. Keep the battery in and the cable connected until the tool is done.

1. Turn the J36 off and remove the SD card.
2. Start the installation and read the prompt before you confirm:

   ```sh
   build/package/tools/macos/flash j36-ultra --verify --reboot
   ```

3. Hold **Power + L1** and connect the cable to the **OTG** port when the tool asks. Release the buttons once it finds the device.

If it stops with an error, do not start the device. Fix the cause and repeat the same command. Keep the files that the tool saves in `firmware/backups/j36-ultra/`.

### 6. Start and set up

Set the date, time and Wi-Fi in **Settings**. Secure connections fail while the clock is wrong. Then put the SD card back in.

> [!IMPORTANT]
> Diamond offers to initialize a card from the stock system. Press **B** to keep your games. **Y starts erasing the whole card.**

## Set up the tiles

Your original game card works as it is. For everything else, use a second card that Diamond initializes. It appears on your Mac as the **VIRTUA** drive.

```text
VIRTUA/
├── roms/       games in folders such as gba, nes or snes
│   └── bios/   BIOS files, if a system needs them
├── ai/
│   └── keys.txt
└── maps/       regions as .pmtiles files
```

Delete `keys.txt` after AI chat confirms that it copied the keys. Never put real keys in this repository.

## What was tested

| Area | Checks | Result |
| --- | --- | --- |
| Runner and apps on ARM Linux with 1 GB of memory | Every new tile and Books opened and closed five times, some with a pause | No crashes, no processes or mounts left behind |
| SD cards | FAT32, exFAT, ext4 and write-protected | Games unchanged, saves kept after a restart |
| Emulators | 246 free homebrew games on Game Boy Advance, NES, Super Nintendo and Mega Drive | No crashes. mGBA refused six games that gpSP runs |
| Damaged files | About 145,000 altered maps, archives, key files and settings | One clear message, no crash |
| Game player | Memory checkers on five emulators, with damaged save files | No errors |
| Dashboard | 1,079 tests on three device profiles | All pass |

**Still open:** speed, sound, buttons, battery use and Wi-Fi on a real J36. The complete firmware was built on December 30, 2026, but it has not run on a device. The PlayStation, arcade, PC Engine, Neo Geo Pocket, WonderSwan and Atari emulators start, but no games were tested in them.

Run the checks for the new tiles with `make test-pad-apps` on the `j36-tiles` branch. They need Python 3 with Pillow and a C compiler.

## The original project

Everything below comes from [Cybertwip/Diamond](https://github.com/Cybertwip/Diamond), which also supports other devices.

| Diamond Home | Virtua |
| :---: | :---: |
| ![Diamond Home cycling through the eleven tiles available on a device with a modem](docs/images/dashboard-carousel.webp) | ![The blue selection moves across Android, Windows and Linux cards in Virtua](docs/images/virtua-launcher.webp) |

[Watch the 720p Home and Virtua tour (MP4)](docs/images/dashboard-carousel.mp4) · [Using the launcher](device/common/APP-MANAGEMENT.md) · [Stream to a computer or TV](tools/stream/README.md)

Open **Virtua** to find Android apps, Windows programs and Linux games together. Installed programs and Power Engine deployments appear automatically. Select the Aurora Store icon at the bottom and press **A** to open the store or **Y** for settings. Press **X**, move an app and press **X** again to save its position.

*The previews use the dashboard and Virtua renderers with simulated status indicators and sample installations. The ReganX card illustrates a deployment with a game name and no icon.*

<details>
<summary>Explore the original Home tiles and touch controls</summary>

| Virtua | NeoGeo |
| :---: | :---: |
| ![Virtua controller](docs/images/dashboard-loops/virtua.webp) | ![NeoGeo logo](docs/images/dashboard-loops/neogeo.webp) |
| **Media** | **Books** |
| ![Media headset](docs/images/dashboard-loops/media.webp) | ![Leather-bound book](docs/images/dashboard-loops/books.webp) |
| **Vault** | **Storage** |
| ![Vault model](docs/images/dashboard-loops/vault.webp) | ![Storage USB drive](docs/images/dashboard-loops/storage.webp) |
| **Settings** | **Xbox** |
| ![Settings dial](docs/images/dashboard-loops/settings.webp) | ![Xbox sphere](docs/images/dashboard-loops/xbox.webp) |
| **Alice** | **Phone** |
| ![Alice envelope and seal](docs/images/dashboard-loops/alice.webp) | ![Diamond phone](docs/images/dashboard-loops/phone.webp) |
| **Camera** | **Touch settings** |
| ![Camera model](docs/images/dashboard-loops/camera.webp) | ![Two-column Settings controls on a tablet](docs/images/settings-touch.png) |

</details>

### Devices

| Device | Build target | Status |
| --- | --- | --- |
| J36 Ultra (MT6592) | `j36-ultra` | Diamond firmware |
| Alcatel OneTouch Pixi 7 / 9006W (MSM8916) | `alcatel-pixi7` | [EDL cable and switch diagram](docs/build-and-flash.md#pixi-7-edl-cable) |
| Joinet J13 | `joinet-j13` | [Stock recovery and ADFU buttons](docs/build-and-flash.md#joinet-j13). Experimental ARMv7 build. |

[Diamond Emulator](docs/emulator.md) boots the ARM32 and ARM64 dashboards in QEMU.
It also includes Galaxy A06, A15 and A55 diagnostic profiles and a native
[Vizio M260VA / M260VA-MX prototype](docs/emulator.md#vizio-m260va-and-m260va-mx).
Its signed ARM926 Linux RAM diagnostic requires a running Diamond loader.
Stock Vizio firmware cannot install it.

### Funding

The original project states that it receives funding from Microsoft. This fork is a separate hobby project and **not a Microsoft product**.

<details>
<summary>Build targets, packages and developer tools</summary>

Finished releases go in `build/package/`. Build files, logs, caches and reports go in `build/stage/`. Each release works independently of staging. See the [output layout](docs/build-and-flash.md#build-outputs).

[![Firmware and host tools](https://github.com/Cybertwip/Diamond/actions/workflows/nightly-firmware.yml/badge.svg?branch=master)](https://github.com/Cybertwip/Diamond/actions/workflows/nightly-firmware.yml)

[GitHub Actions](docs/nightly-firmware.md) publishes four board packages, shared ARM32 and ARM64 apps images and tools for macOS, Windows and Linux. Each run keeps its artifacts for one day.

Use `make arduino` for the [RAM64 C/C++ library for Arduino AVR](RAM64/arduino/RAM64/README.md). Use `make test-arduino` to check both example sketches on Uno and Mega toolchains.

Use `make mega` for the [Arduino Mega simulator and serial panel](RAM64/mega/README.md). The [handover](RAM64/HANDOVER.md) covers build targets, package locations and verification.

Run `make dram` for both [J36 memory worker images](RAM64/dram/README.md) in `build/package/ram64/j36-ultra/`. Run `make hyper` for the [Hyper64 launcher](RAM64/HyperLauncher/README.md) in `build/package/hyperram/`. These targets run offline and do not flash hardware.

Run `make platform` to build and verify the [RAM64 platform apps](RAM64/README.md#build-the-apps) in `build/package/ram64/apps/`.

Download the finished packages from [RAM64 apps in GitHub Actions](RAM64/README.md#github-actions-artifacts).
Diamond's [Linux Hyper64 driver](device/common/hyperram/README.md) provides a 16× logical memory window. Device Info lists Hyper RAM first and physical RAM separately.
Use `make platform PLATFORM="android windows"` for just the APK and Windows executables.

Run `make tools` for the current host or select `PLATFORM=macos`, `PLATFORM=windows` or `PLATFORM=linux`. See [host prerequisites](docs/build-and-flash.md#host-tools) for cross builds.

```sh
make tools
make j36-ultra -j16      # J36 Ultra
# or
make alcatel-pixi7 -j16  # Pixi 7 / 9006W
# or
make joinet-j13 -j16  # Joinet J13 / ARM32
```

Board targets build firmware in `build/package/arm/<board>/` independently of the apps image.
Run `make apps -j16` to build `build/package/arm/apps.img` independently of firmware.
Use `make apps ARCHITECTURE=64 -j16` for ARM64.
The standard J13 boot loads an installed, versioned ARM32 apps image.
To build and pin a matching pair, use `make joinet-j13 WITH_APPS=1 -j16`.
The Pixi requires `make alcatel-pixi7 WITH_APPS=1 -j16` to mount apps.
[Diamond Vault](apps/vault/README.md) ships in the shared apps image. Open the
lock tile on the dashboard for local PIN setup and USB key controls.
See [Diamond updates](docs/updates.md) for signed SD, USB and Wi-Fi updates and the monthly release process.
For the [experimental Pixi 7 ARM64 profile](docs/build-and-flash.md#experimental-pixi-7-arm64-build),
use `make alcatel-pixi7 ARCHITECTURE=64 -j12`. Bootloader support is unverified.
Firmware builds skip test suites and test-only binaries. Run `make test-build-pipeline` separately for build and packaging tests.
The ARM32 Android runtime uses [vendored app sources](apps/VENDORED-ANDROID.md), with no Git fetches or submodules for app dependencies.

**Installing Diamond?** Read the [build and flash guide](docs/build-and-flash.md) first. Back up your data and confirm the exact board before writing firmware. Preview a [full install](docs/build-and-flash.md#full-install) with `./flash <board> --dry-run`. Run `./flash <board>` for a prompted install of all supported components.

- [Deploy and debug apps](device/common/APP-DEPLOYMENT.md)
- [Legacy host-side component updates](device/common/COMPONENT-OTA.md)
- [License notices](LICENSES.md)

</details>

## Licenses and credits

Diamond's own code is available under [MPL 2.0 or GPL 2.0 or later](device/j36-ultra/LICENSE). The [license notices](https://github.com/Maruvictor/Diamond/blob/j36-tiles/LICENSES.md) list every included part. **PicoDrive and FinalBurn Neo do not allow commercial use**, so remove them before you sell a device or image with this system.

- Board games: [@maru_concepts](https://www.instagram.com/maru_concepts/)
- Map data: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, prepared by [Protomaps](https://protomaps.com/)
- Games in the pictures: Thwaite and Concentration Room © Damian Yerrick (GPL 3.0), Blast Arena Advance © Mathew Carr (MIT)

The app pictures are screens from the test system. The J36 Ultra around the Home screen is a drawing, not a photo.
