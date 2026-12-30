// SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
#pragma once
#include <linux/magic.h>
#include <sys/statfs.h>
#include "android-sd.h"

// An app sees its own public folder read-only, plus its own private state.
// It never sees the root of Diamond's card or another app's profile.
static bool app_folder(const char *path, const char *name, const char *target, bool state) {
    int volume = open(path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (volume < 0) return false;
    bool bound = diamond_bind_directory(volume, name, target, state, state);
    close(volume);
    return bound;
}

static void app_card(const char *name, const char *target, const char *scratch) {
    int card = diamond_sd_find_mounted(true);
    bool temporary = card == -1;
    if (temporary) card = diamond_sd_mount_card(scratch, true);
    if (card >= 0) {
        diamond_bind_directory(card, name, target, false, false);
        close(card);
        if (temporary) umount(scratch);
    }
    rmdir(scratch);  // the next mount expects to create it
}

// An expanded apps image takes the space of the private eMMC volume. Diamond
// then keeps settings in a tmpfs that is empty after every restart. Use a
// private folder on the ext4 card in that case.
static void app_state(const char *name, const char *target, const char *scratch) {
    const char *internal = "/run/diamond-userdata/diamond";
    struct statfs fs;
    bool lasting = !statfs(internal, &fs) && fs.f_type != TMPFS_MAGIC;
    if (lasting && app_folder(internal, name, target, true)) return;
    char hidden[64];
    rmdir(scratch);
    if (snprintf(hidden, sizeof hidden, ".diamond-%s", name) < (int)sizeof hidden &&
        !diamond_bind_sd_environment(target, scratch, 65534, hidden)) return;
    if (!lasting) app_folder(internal, name, target, true);
}

// A game card from the stock system is FAT or exFAT. Show it read-only and
// keep saves in one folder on it, so it still works in the original firmware.
static bool app_game_card(const char *target, const char *state, const char *scratch) {
    int card = diamond_sd_find_mounted(true);
    if (card >= 0 || card == -2) { if (card >= 0) close(card); return false; }
    card = diamond_sd_mount_card(scratch, true);
    if (card < 0) { rmdir(scratch); return false; }
    struct statfs fs;
    struct stat st;
    bool fat = !fstatfs(card, &fs) && fs.f_type != EXT4_SUPER_MAGIC && !fstat(card, &st);
    close(card);
    char link[64], name[NAME_MAX + 1], device[NAME_MAX + 8];
    bool bound = false;
    if (fat) {
        snprintf(link, sizeof link, "/sys/dev/block/%u:%u", major(st.st_dev), minor(st.st_dev));
        char path[PATH_MAX];
        ssize_t n = readlink(link, path, sizeof path - 1);
        const char *base = n > 0 ? (path[n] = 0, strrchr(path, '/')) : NULL;
        fat = base && snprintf(name, sizeof name, "%s", base + 1) < (int)sizeof name;
    }
    umount(scratch);
    if (!fat) { rmdir(scratch); return false; }
    snprintf(device, sizeof device, "/dev/%s", name);
    const unsigned long flags = MS_NOSUID | MS_NODEV | MS_NOEXEC;
    const char *owner = "uid=65534,gid=65534,dmask=0077,fmask=0177";
    bool writable = !mount(device, scratch, "vfat", flags, owner) || !mount(device, scratch, "exfat", flags, owner);
    // A write-protected card can still be played.
    if (!writable && mount(device, scratch, "vfat", flags | MS_RDONLY, owner) &&
        mount(device, scratch, "exfat", flags | MS_RDONLY, owner)) { rmdir(scratch); return false; }
    if (!mkdir(target, 0755) && !mount(scratch, target, NULL, MS_BIND, NULL))
        bound = !mount(NULL, target, NULL, MS_BIND | MS_REMOUNT | MS_RDONLY | flags, NULL);
    if (bound && writable) {
        char saves[PATH_MAX];
        snprintf(saves, sizeof saves, "%s/diamond-saves", scratch);
        if ((!mkdir(saves, 0700) || errno == EEXIST) && !mkdir(state, 0700) && mount(saves, state, NULL, MS_BIND, NULL))
            rmdir(state);
    }
    umount2(scratch, MNT_DETACH);
    rmdir(scratch);
    return bound;
}
