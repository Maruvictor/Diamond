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

// Bind an app's public folder from the card and its private state.
// An expanded apps image takes the space of the private eMMC volume. Diamond
// then keeps settings in a tmpfs that is empty after every restart. The state
// goes to a private folder on the ext4 card in that case. Both folders share
// one mount, because a second one cannot change read-only to writable.
static void app_storage(const char *public, const char *public_target,
                        const char *state, const char *state_target, const char *scratch) {
    const char *internal = "/run/diamond-userdata/diamond";
    struct statfs fs;
    bool stored = !statfs(internal, &fs) && fs.f_type != TMPFS_MAGIC && app_folder(internal, state, state_target, true);
    bool temporary = false;
    int card = stored ? -1 : diamond_sd_find_mounted(false);
    if (card == -1) card = diamond_sd_find_mounted(true);
    if (card == -1 && !stored) {
        card = diamond_sd_mount_card(scratch, false);
        if (card < 0) rmdir(scratch);
        temporary = card >= 0;
    }
    if (card == -1) {
        card = diamond_sd_mount_card(scratch, true);
        temporary = card >= 0;
    }
    if (card >= 0) {
        char hidden[64];
        if (!stored && snprintf(hidden, sizeof hidden, ".diamond-%s", state) < (int)sizeof hidden)
            stored = !diamond_bind_sd_profile(card, state_target, 65534, hidden);
        if (public) diamond_bind_directory(card, public, public_target, false, false);
        close(card);
        if (temporary) umount(scratch);
    }
    rmdir(scratch);  // the next mount expects to create it
    if (!stored) {
        rmdir(state_target);
        app_folder(internal, state, state_target, true);
    }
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
