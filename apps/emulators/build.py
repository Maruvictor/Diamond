#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
"""Build the player and its emulator cores for a Cortex-A7 with NEON.
Every source is a pinned Git commit, so a changed download fails."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
CPU = "-mcpu=cortex-a7 -mfpu=neon-vfpv4 -mfloat-abi=hard -marm"
# name: (repository, commit, license file)
CORES = {
    "mgba": ("libretro/mgba", "0756cfb071bf1031b60777cfa02efa360a015c32", "LICENSE"),
    "gpsp": ("libretro/gpsp", "e887ade1761fbd7622ad0f41e7966741b8e7e8ba", "COPYING"),
    "fceumm": ("libretro/libretro-fceumm", "87b5e80c9a1c9c4cc4b5ebd9cf4443ca358b257a", "Copying"),
    "supafaust": ("libretro/supafaust", "642d1d1b6684aa7e306a02a89885f3f5456a5157", "COPYING"),
    "pcsx": ("libretro/pcsx_rearmed", "e18c57469424764a191275868fa292da5899cb42", "COPYING"),
    "pce": ("libretro/beetle-pce-fast-libretro", "2e08e70fdb558ad865b738d48ffab5b03c4716e7", "COPYING"),
    "ngp": ("libretro/beetle-ngp-libretro", "a50d5ac288a81f2104ddf43195a4efdd15c72227", "COPYING"),
    "wswan": ("libretro/beetle-wswan-libretro", "77d26500ac23f7d30ecfd4014a9ce2bdcbe67963", "COPYING"),
    "stella": ("libretro/stella2014-libretro", "7d1361e407e63f29e52892655069e5fb4096e691", "stella/license.txt"),
    # These two licenses do not allow commercial use. See README.md.
    "picodrive": ("libretro/picodrive", "dbdec263599e9aed2a845899ee7e2c32ee74ef0c", "COPYING"),
    "fbneo": ("libretro/FBNeo", "c80a9ca5fec60d8928012ed05bed22f62aafeb9f", "src/license.txt"),
}
MGBA_OFF = ("BUILD_QT", "BUILD_SDL", "BUILD_GL", "BUILD_GLES2", "BUILD_GLES3", "USE_EPOXY", "USE_PNG", "USE_ZLIB", "USE_LIBZIP",
            "USE_MINIZIP", "USE_SQLITE3", "USE_FFMPEG", "USE_ELF", "USE_EDITLINE", "USE_LUA", "USE_JSON_C", "USE_FREETYPE", "USE_DISCORD_RPC")


def run(*command, cwd=None):
    print("+", *command, flush=True)
    subprocess.run([str(c) for c in command], cwd=cwd, check=True)


def fetch(repository, commit, source):
    if (source / ".git/HEAD").exists():
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source, capture_output=True, text=True).stdout.strip()
        if head == commit:
            return
        shutil.rmtree(source)
    source.mkdir(parents=True, exist_ok=True)
    run("git", "init", "-q", cwd=source)
    run("git", "fetch", "-q", "--depth", "1", f"https://github.com/{repository}", commit, cwd=source)
    run("git", "checkout", "-q", commit, cwd=source)
    run("git", "submodule", "update", "-q", "--init", "--depth", "1", "--recursive", cwd=source)


def compile_core(name, source, prefix, sdk, jobs):
    root = f" --sysroot={sdk}" if sdk else ""
    tools = [f"CC={prefix}gcc{root} {CPU}", f"CXX={prefix}g++{root} {CPU}", f"AR={prefix}ar"]
    if name == "mgba":
        toolchain = source / "diamond-toolchain.cmake"
        toolchain.write_text(f"""set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR armv7l)
set(CMAKE_C_COMPILER {prefix}gcc)
set(CMAKE_CXX_COMPILER {prefix}g++)
{f'set(CMAKE_SYSROOT "{sdk}")' if sdk else ''}
set(CMAKE_FIND_ROOT_PATH "{sdk or '/usr/arm-linux-gnueabihf'}")
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
""")
        run("cmake", "-S", source, "-B", source / "diamond", f"-DCMAKE_TOOLCHAIN_FILE={toolchain}", "-DCMAKE_BUILD_TYPE=Release",
            f"-DCMAKE_C_FLAGS={CPU} -O3", "-DBUILD_LIBRETRO=ON", "-DSKIP_LIBRARY=ON", *(f"-D{o}=OFF" for o in MGBA_OFF))
        run("cmake", "--build", source / "diamond", f"-j{jobs}")
        return next((source / "diamond").glob("*libretro*.so"))
    folder, options = source, ["platform=unix"]
    if name == "gpsp":
        options = ["platform=classic_armv7_a7"]
    elif name == "picodrive":
        # This generator writes ARM assembly and must run on the build host.
        run("make", "-C", source / "cpu/cyclone", "CC=gcc", "CXX=g++", "CONFIG_FILE=../cyclone_config.h")
        options = ["-f", "Makefile.libretro", "platform=classic_armv7_a7"]
    elif name == "pcsx":
        options = ["-f", "Makefile.libretro", "platform=unixarmv7neonhardfloat"]
    elif name == "fceumm":
        options = ["-f", "Makefile.libretro", "platform=unix"]
    elif name == "fbneo":
        folder, options = source / "src/burner/libretro", ["platform=classic_armv7_a7"]
    run("make", f"-j{jobs}", *tools, *options, cwd=folder)
    return next(folder.glob("*libretro*.so"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cc", default="arm-linux-gnueabihf-", help="compiler prefix")
    parser.add_argument("--sdk", type=Path, help="target system root")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--only", nargs="*", choices=CORES)
    args = parser.parse_args()
    work, output = args.work.resolve(), args.output.resolve()
    sdk = args.sdk.resolve() if args.sdk else None
    for folder in ("bin", "cores", "licenses"):
        (output / folder).mkdir(parents=True, exist_ok=True)
    for name in args.only if args.only is not None else CORES:
        repository, commit, license_file = CORES[name]
        source = work / name
        fetch(repository, commit, source)
        shutil.copyfile(compile_core(name, source, args.cc, sdk, args.jobs), output / "cores" / f"{name}.so")
        run(args.cc + "strip", "--strip-unneeded", output / "cores" / f"{name}.so")
        shutil.copyfile(source / license_file, output / "licenses" / f"{name}.txt")
        (output / "licenses" / f"{name}.source").write_text(f"https://github.com/{repository}/tree/{commit}\n")
    if args.only is not None:
        return
    player = output / "bin/player"
    run(args.cc + "gcc", *([f"--sysroot={sdk}"] if sdk else []), *CPU.split(), "-O2", "-Wall", "-Wextra",
        HERE / "player.c", "-o", player, "-lSDL2", "-ldl", "-lm")
    run(args.cc + "strip", "--strip-unneeded", player)
    for script in (HERE / "emulators.py", HERE / "systems.py", HERE.parent / "assistant/padkeys.py"):
        shutil.copyfile(script, output / script.name)


if __name__ == "__main__":
    main()
