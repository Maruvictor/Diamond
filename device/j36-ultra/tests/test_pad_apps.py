"""Test the runner code for the AI chat, Web, Maps, Board games and Retro games tiles."""

from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
RUNNER = (ROOT / "device/j36-ultra/tools/app-runner.c").read_text()
STORAGE = (ROOT / "device/common/pad-apps.h").read_text()


def cut(source, first, last):
    start = source.index(first)
    return source[start:source.index(last, start)]


class PadApps(unittest.TestCase):
    def run_c(self, source):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / "test"
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-x", "c", "-", "-o", exe],
                           input=source, text=True, check=True)
            subprocess.run([exe], check=True, timeout=20)

    def test_games_receive_held_buttons(self):
        self.run_c(r"""
#include <assert.h>
#include <linux/input.h>
#include <stdbool.h>
#include <string.h>
typedef int Display;
typedef unsigned KeySym;
enum { XK_Up=1, XK_Down, XK_Left, XK_Right, XK_F1, XK_F2, XK_F3, XK_F4, XK_F5, XK_F6, XK_F7, XK_F8, XK_F9, XK_Escape, XK_Prior, XK_Next, KEYS };
struct AbsAxis { int unused; };
struct InputDevice { bool pad; signed char held[2]; struct AbsAxis axes[2]; };
static bool down[KEYS];
static unsigned changes;
static void key(Display *d, KeySym k, bool on) { (void)d; assert(down[k] != on); down[k] = on; changes++; }
static float stick_value(struct AbsAxis *a, int value) { (void)a; return value / 100.f; }
""" + cut(RUNNER, "static void emulator_axis(", "// A launcher and its guest can share X11.") + r"""
static struct InputDevice pad = {.pad = true};
static void send(unsigned type, unsigned code, int value) {
    struct input_event e = {.type = type, .code = code, .value = value};
    emulator_input(NULL, &pad, e);
}
int main(void) {
    send(EV_KEY, BTN_SOUTH, 1); assert(down[XK_F1]);
    send(EV_KEY, BTN_SOUTH, 2); assert(changes == 1);          // the driver's repeat is not a new press
    send(EV_KEY, BTN_START, 1); send(EV_KEY, BTN_SELECT, 1); assert(down[XK_F4] && down[XK_F5] && down[XK_F1]);
    send(EV_KEY, BTN_SOUTH, 0); assert(!down[XK_F1] && down[XK_F4]);
    send(EV_ABS, ABS_HAT0X, -1); assert(down[XK_Left]);
    send(EV_ABS, ABS_HAT0X, 1); assert(!down[XK_Left] && down[XK_Right]);
    send(EV_ABS, ABS_HAT0X, 0); assert(!down[XK_Right]);
    send(EV_ABS, ABS_Y, 50); assert(!down[XK_Down]);
    send(EV_ABS, ABS_Y, 60); assert(down[XK_Down]);
    send(EV_ABS, ABS_Y, 40); assert(down[XK_Down]);            // a resting stick does not flicker
    send(EV_ABS, ABS_Y, 20); assert(!down[XK_Down]);
}
""")

    def test_closing_an_app_ends_its_helpers(self):
        self.run_c(r"""
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static uint64_t monotonic_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000ull + t.tv_nsec / 1000000; }
""" + cut(RUNNER, "static unsigned signal_children(", "static void stop_with_parent(") + r"""
int main(void) {
    int ready[2]; pid_t helper;
    assert(!pipe(ready) && !prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0));
    pid_t server = fork();
    if (!server) { alarm(10); pause(); _exit(0); }
    pid_t app = fork();
    if (!app) {  // like dbus-run-session: it ends, but its helper does not
        if (!(helper = fork())) {
            setsid();
            alarm(10);  // do not outlive a failed test
            signal(SIGTERM, SIG_IGN);
            prctl(PR_SET_NAME, "odd) S 1 (name", 0, 0, 0);
            helper = getpid();
            assert(write(ready[1], &helper, sizeof helper) == sizeof helper);
            for (;;) pause();
        }
        _exit(0);
    }
    assert(read(ready[0], &helper, sizeof helper) == sizeof helper);
    assert(waitpid(app, NULL, 0) == app && !kill(helper, 0));
    uint64_t start = monotonic_ms();
    stop_helpers(server);
    assert(monotonic_ms() - start < 1900);
    assert(kill(helper, 0) && errno == ESRCH);
    assert(!kill(server, 0) && waitpid(server, NULL, WNOHANG) == 0);
    kill(server, SIGKILL);
}
""")

    def test_private_state_is_lasting_when_the_device_allows_it(self):
        self.run_c(r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define TMPFS_MAGIC 0x01021994
struct statfs { long f_type; };
static long internal_type; static int writable, readable, mount_rw, mount_ro; static bool profile_ok;
static char state_at[32]; static int public_from, umounts, closed;
static int fake_statfs(const char *p, struct statfs *s) { (void)p; s->f_type = internal_type; return 0; }
#define statfs(path, result) fake_statfs(path, result)
static int diamond_sd_find_mounted(bool reading) { return reading ? readable : writable; }
static int diamond_sd_mount_card(const char *p, bool reading) { (void)p; return reading ? mount_ro : mount_rw; }
static int diamond_bind_sd_profile(int card, const char *t, unsigned owner, const char *name) {
    (void)t; assert(owner == 65534 && !strcmp(name, ".diamond-maps-state"));
    if (!profile_ok || card >= 20) return -1;
    strcpy(state_at, "card"); return 0;
}
static bool diamond_bind_directory(int card, const char *n, const char *t, bool state, bool create) {
    (void)t; assert(!strcmp(n, "maps") && !state && !create); public_from = card; return true;
}
static bool app_folder(const char *p, const char *n, const char *t, bool state) {
    (void)p; (void)t; assert(state && !strcmp(n, "maps-state"));
    strcpy(state_at, internal_type == TMPFS_MAGIC ? "memory" : "internal"); return true;
}
static int fake_close(int fd) { (void)fd; closed++; return 0; }
static int umount(const char *p) { (void)p; umounts++; return 0; }
static int rmdir(const char *p) { (void)p; return 0; }
#define close fake_close
""" + cut(STORAGE, "static void app_storage(", "// A game card from the stock system") + r"""
// Cards 10 to 19 are writable, 20 to 29 are read-only.
static void check(long type, int rw, int ro, int new_rw, int new_ro, bool ok, const char *state, int from, int unmounted) {
    internal_type = type; writable = rw; readable = ro; mount_rw = new_rw; mount_ro = new_ro; profile_ok = ok;
    *state_at = 0; public_from = umounts = closed = 0;
    app_storage("maps", "/maps", "maps-state", "/state", "/scratch");
    if (strcmp(state_at, state) || public_from != from || umounts != unmounted || closed != (from > 0)) {
        fprintf(stderr, "state %s, expected %s; card %d, expected %d; unmounted %d\n", state_at, state, public_from, from, umounts);
        assert(0);
    }
}
int main(void) {
    const long ext4 = 0xEF53, memory = TMPFS_MAGIC;
    check(ext4, 11, 21, -1, -1, true, "internal", 21, 0);     // lasting internal storage comes first
    check(ext4, -1, -1, -1, 22, true, "internal", 22, 1);     // the card is then only read
    check(memory, 11, 21, -1, -1, true, "card", 11, 0);       // one mount for both folders
    check(memory, -1, -1, 12, 22, true, "card", 12, 1);
    check(memory, -1, -1, -1, 22, true, "memory", 22, 1);     // a write-protected card
    check(memory, 11, 21, -1, -1, false, "memory", 11, 0);    // someone else's folder
    check(memory, -1, -1, -1, -1, true, "memory", 0, 0);      // no card
    check(memory, -2, -2, -1, -1, true, "memory", 0, 0);      // two cards: do not guess
}
""")


if __name__ == "__main__":
    unittest.main()
