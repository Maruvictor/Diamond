// SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
#pragma once
#include "android-sd.h"

// An app sees its own public folder read-only, plus its own private state.
// It never sees the card root or another app's profile.
static void app_volume(const char *path, const char *name, const char *target, bool state) {
    int volume = open(path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (volume < 0) return;
    diamond_bind_directory(volume, name, target, state, state);
    close(volume);
}

static void app_card(const char *name, const char *target, const char *scratch) {
    int card = diamond_sd_find_mounted(true);
    bool temporary = card == -1;
    if (temporary) card = diamond_sd_mount_card(scratch, true);
    if (card < 0) return;
    diamond_bind_directory(card, name, target, false, false);
    close(card);
    if (temporary) umount(scratch);
}
