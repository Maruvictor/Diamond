// SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
// A small libretro frontend for the J36 Ultra: one core, one game, one window.
// The library screen starts it and gets the terminal state back through exec.
#define _GNU_SOURCE
#include <SDL2/SDL.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <math.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "libretro.h"

enum { RESUME, SAVE, LOAD, SLOT, FAST, SHAPE, RESET, QUIT, ITEMS };
enum { T_SAVED, T_LOADED, T_EMPTY, T_FAILED, T_FAST_ON, T_FAST_OFF, T_SLOT, T_HINT = T_SLOT + 4 };
#define ROW 34
#define FIELDS 256

static struct {
    void (*init)(void), (*deinit)(void), (*run)(void), (*reset)(void), (*unload)(void);
    void (*env)(retro_environment_t), (*video)(retro_video_refresh_t), (*sample)(retro_audio_sample_t);
    void (*batch)(retro_audio_sample_batch_t), (*poll)(retro_input_poll_t), (*state)(retro_input_state_t);
    void (*info)(struct retro_system_info *), (*av)(struct retro_system_av_info *), (*port)(unsigned, unsigned);
    bool (*load)(const struct retro_game_info *), (*save_state)(void *, size_t), (*load_state)(const void *, size_t);
    size_t (*state_size)(void), (*memory_size)(unsigned);
    void *(*memory)(unsigned);
} core;

static SDL_Renderer *renderer;
static SDL_Texture *frame, *menu, *menu_on, *toasts;
static SDL_AudioDeviceID audio;
static struct retro_system_av_info av;
static unsigned format = SDL_PIXELFORMAT_ARGB1555, frame_w, frame_h, texture_w, texture_h, rotation;
static uint32_t buttons;
static bool fast, stretch, skip, drawn;
static int toast = -1, slot, rate;
static Uint32 toast_until;
static volatile sig_atomic_t stopping;
static const char *system_dir, *save_dir, *stem;
static uint8_t *sram_seen;
static struct { char *key, *value; } options[FIELDS];
static unsigned option_count;

static void on_stop(int sig) { (void)sig; stopping = 1; }
static void show(int message) { toast = message; toast_until = SDL_GetTicks() + 1500; }

static void core_log(enum retro_log_level level, const char *text, ...) {
    if (level < RETRO_LOG_WARN) return;
    va_list args;
    va_start(args, text);
    vfprintf(stderr, text, args);
    va_end(args);
}

static const char *option(const char *key) {
    for (unsigned i = 0; i < option_count; i++) if (!strcmp(options[i].key, key)) return options[i].value;
    return NULL;
}
static void set_option(const char *key, const char *value, size_t length, bool force) {
    for (unsigned i = 0; i < option_count; i++) if (!strcmp(options[i].key, key)) {
        if (force) { free(options[i].value); options[i].value = strndup(value, length); }
        return;
    }
    if (option_count == FIELDS) return;
    options[option_count].key = strdup(key);
    options[option_count++].value = strndup(value, length);
}

static bool environment(unsigned command, void *data) {
    switch (command) {
    case RETRO_ENVIRONMENT_GET_CAN_DUPE: *(bool *)data = true; return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY: *(const char **)data = system_dir; return true;
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: *(const char **)data = save_dir; return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ((struct retro_log_callback *)data)->log = core_log; return true;
    case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS: return true;
    case RETRO_ENVIRONMENT_GET_LANGUAGE: *(unsigned *)data = RETRO_LANGUAGE_ENGLISH; return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION: *(unsigned *)data = 0; return true;
    case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE: if (data) *(int *)data = skip ? 2 : 3; return true;
    case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
    case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL: return true;
    case RETRO_ENVIRONMENT_SHUTDOWN: stopping = 1; return true;
    case RETRO_ENVIRONMENT_SET_ROTATION: rotation = *(const unsigned *)data & 3; return true;
    case RETRO_ENVIRONMENT_SET_GEOMETRY:
        av.geometry = *(const struct retro_game_geometry *)data;
        return true;
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
        av = *(const struct retro_system_av_info *)data;
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        switch (*(const enum retro_pixel_format *)data) {
        case RETRO_PIXEL_FORMAT_0RGB1555: format = SDL_PIXELFORMAT_ARGB1555; return true;
        case RETRO_PIXEL_FORMAT_XRGB8888: format = SDL_PIXELFORMAT_RGB888; return true;
        case RETRO_PIXEL_FORMAT_RGB565: format = SDL_PIXELFORMAT_RGB565; return true;
        default: return false;
        }
    case RETRO_ENVIRONMENT_SET_VARIABLES:
        // "Description; default|other|other"
        for (const struct retro_variable *v = data; v && v->key && v->value; v++) {
            const char *start = strstr(v->value, "; ");
            if (start) set_option(v->key, start + 2, strcspn(start + 2, "|"), false);
        }
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *v = data;
        v->value = option(v->key);
        return v->value != NULL;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: *(bool *)data = false; return true;
    default: return false;
    }
}

static void video(const void *data, unsigned width, unsigned height, size_t pitch) {
    if (!data || skip || !width || !height) return;
    if (!frame || width > texture_w || height > texture_h) {
        if (frame) SDL_DestroyTexture(frame);
        texture_w = SDL_max(width, av.geometry.max_width);
        texture_h = SDL_max(height, av.geometry.max_height);
        frame = SDL_CreateTexture(renderer, format, SDL_TEXTUREACCESS_STREAMING, texture_w, texture_h);
        if (!frame) { fprintf(stderr, "Player: %s\n", SDL_GetError()); stopping = 1; return; }
    }
    SDL_UpdateTexture(frame, &(SDL_Rect){0, 0, width, height}, data, pitch);
    frame_w = width; frame_h = height;
    drawn = true;
}

static size_t batch(const int16_t *data, size_t frames) {
    if (audio && !fast) SDL_QueueAudio(audio, data, frames * 4);
    return frames;
}
static void sample(int16_t left, int16_t right) {
    // Collect single samples. A queue call for each would be slow.
    static int16_t buffer[512];
    static unsigned used;
    buffer[used++] = left; buffer[used++] = right;
    if (used == 512) { batch(buffer, 256); used = 0; }
}

static const struct { SDL_Keycode key; unsigned button; } KEYS[] = {
    {SDLK_UP, RETRO_DEVICE_ID_JOYPAD_UP}, {SDLK_DOWN, RETRO_DEVICE_ID_JOYPAD_DOWN},
    {SDLK_LEFT, RETRO_DEVICE_ID_JOYPAD_LEFT}, {SDLK_RIGHT, RETRO_DEVICE_ID_JOYPAD_RIGHT},
    {SDLK_F1, RETRO_DEVICE_ID_JOYPAD_A}, {SDLK_ESCAPE, RETRO_DEVICE_ID_JOYPAD_B},
    {SDLK_F3, RETRO_DEVICE_ID_JOYPAD_X}, {SDLK_F2, RETRO_DEVICE_ID_JOYPAD_Y},
    {SDLK_F4, RETRO_DEVICE_ID_JOYPAD_START}, {SDLK_F5, RETRO_DEVICE_ID_JOYPAD_SELECT},
    {SDLK_PAGEUP, RETRO_DEVICE_ID_JOYPAD_L}, {SDLK_PAGEDOWN, RETRO_DEVICE_ID_JOYPAD_R},
    {SDLK_F6, RETRO_DEVICE_ID_JOYPAD_L2}, {SDLK_F7, RETRO_DEVICE_ID_JOYPAD_R2},
    {SDLK_F8, RETRO_DEVICE_ID_JOYPAD_L3}, {SDLK_F9, RETRO_DEVICE_ID_JOYPAD_R3},
};
static void poll_input(void) {}
static int16_t input_state(unsigned port, unsigned device, unsigned index, unsigned id) {
    (void)index;
    if (port || (device & RETRO_DEVICE_MASK) != RETRO_DEVICE_JOYPAD) return 0;
    if (id == RETRO_DEVICE_ID_JOYPAD_MASK) return (int16_t)buttons;
    return id < 16 && (buttons >> id & 1);
}

static bool path_for(char *out, size_t size, const char *suffix) {
    return snprintf(out, size, "%s/%s%s", save_dir, stem, suffix) < (int)size;
}
// Replace a save only after the new one is complete, so a power cut keeps the old one.
static bool write_file(const char *suffix, const void *data, size_t size) {
    char path[PATH_MAX], part[PATH_MAX];
    if (!path_for(path, sizeof path, suffix) || !path_for(part, sizeof part, ".part")) return false;
    int fd = open(part, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) return false;
    size_t done = 0;
    while (done < size) {
        ssize_t n = write(fd, (const char *)data + done, size - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        done += n;
    }
    bool ok = done == size && !fsync(fd);
    ok = !close(fd) && ok && !rename(part, path);
    if (!ok) unlink(part);
    return ok;
}
static void *read_file(const char *path, size_t *size) {
    FILE *file = fopen(path, "rb");
    if (!file) return NULL;
    void *data = NULL;
    long length = fseek(file, 0, SEEK_END) ? -1 : ftell(file);
    if (length > 0 && length < 256 << 20 && !fseek(file, 0, SEEK_SET) && (data = malloc(length)) &&
        fread(data, 1, length, file) != (size_t)length) { free(data); data = NULL; }
    fclose(file);
    if (data) *size = length;
    return data;
}

static void store_sram(void) {
    size_t size = core.memory_size(RETRO_MEMORY_SAVE_RAM);
    void *memory = core.memory(RETRO_MEMORY_SAVE_RAM);
    if (!size || !memory || !sram_seen || !memcmp(memory, sram_seen, size)) return;
    if (write_file(".srm", memory, size)) memcpy(sram_seen, memory, size);
    else show(T_FAILED);
}
static void open_sram(void) {
    size_t size = core.memory_size(RETRO_MEMORY_SAVE_RAM), length = 0;
    void *memory = core.memory(RETRO_MEMORY_SAVE_RAM);
    char path[PATH_MAX];
    if (!size || !memory) return;
    void *data = path_for(path, sizeof path, ".srm") ? read_file(path, &length) : NULL;
    if (data) memcpy(memory, data, length < size ? length : size);
    free(data);
    if ((sram_seen = malloc(size))) memcpy(sram_seen, memory, size);
}
static void state_file(bool save) {
    char suffix[16], path[PATH_MAX];
    snprintf(suffix, sizeof suffix, ".state%d", slot);
    size_t size = core.state_size(), length = 0;
    if (save) {
        void *data = size ? calloc(1, size) : NULL;
        show(data && core.save_state(data, size) && write_file(suffix, data, size) ? T_SAVED : T_FAILED);
        free(data);
        return;
    }
    void *data = path_for(path, sizeof path, suffix) ? read_file(path, &length) : NULL;
    show(!data ? T_EMPTY : core.load_state(data, length) ? T_LOADED : T_FAILED);
    free(data);
}

static void present(int selected) {
    int width, height;
    SDL_GetRendererOutputSize(renderer, &width, &height);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
    SDL_RenderClear(renderer);
    if (frame && frame_w) {
        double aspect = av.geometry.aspect_ratio > 0 ? av.geometry.aspect_ratio :
            (double)av.geometry.base_width / SDL_max(1u, av.geometry.base_height);
        bool sideways = rotation & 1;
        if (sideways) aspect = 1 / aspect;
        int w = width, h = height;
        if (!stretch) { if (width > height * aspect) w = (int)(height * aspect + .5); else h = (int)(width / aspect + .5); }
        SDL_Rect source = {0, 0, frame_w, frame_h};
        SDL_Rect target = sideways ? (SDL_Rect){(width - h) / 2, (height - w) / 2, h, w} : (SDL_Rect){(width - w) / 2, (height - h) / 2, w, h};
        if (rotation) SDL_RenderCopyEx(renderer, frame, &source, &target, -90. * rotation, NULL, SDL_FLIP_NONE);
        else SDL_RenderCopy(renderer, frame, &source, &target);
    }
    if (selected >= 0 && menu) {
        int w, h;
        SDL_QueryTexture(menu, NULL, NULL, &w, &h);
        SDL_Rect box = {(width - w) / 2, (height - h) / 2, w, h};
        SDL_RenderCopy(renderer, menu, NULL, &box);
        SDL_Rect row = {0, ROW * (selected + 1), w, ROW}, at = {box.x, box.y + row.y, w, ROW};
        if (menu_on) SDL_RenderCopy(renderer, menu_on, &row, &at);
    }
    if (toast >= 0 && toasts) {
        int w, h;
        SDL_QueryTexture(toasts, NULL, NULL, &w, &h);
        SDL_Rect row = {0, toast * ROW, w, ROW}, at = {(width - w) / 2, height - ROW - 12, w, ROW};
        SDL_RenderCopy(renderer, toasts, &row, &at);
    }
    SDL_RenderPresent(renderer);
}

// Returns false when the player leaves the game.
static bool menu_loop(void) {
    int selected = RESUME;
    bool leave = false;
    if (audio) { SDL_PauseAudioDevice(audio, 1); SDL_ClearQueuedAudio(audio); }
    store_sram();
    while (!leave && !stopping) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {
            if (event.type == SDL_QUIT) stopping = 1;
            if (event.type != SDL_KEYDOWN) continue;
            SDL_Keycode key = event.key.keysym.sym;
            if (key == SDLK_UP) selected = (selected + ITEMS - 1) % ITEMS;
            else if (key == SDLK_DOWN) selected = (selected + 1) % ITEMS;
            else if (key == SDLK_ESCAPE) leave = true;
            else if (selected == SLOT && (key == SDLK_LEFT || key == SDLK_RIGHT)) {
                slot = (slot + (key == SDLK_RIGHT ? 1 : 3)) % 4;
                show(T_SLOT + slot);
            } else if (key == SDLK_F1 || key == SDLK_RETURN || key == SDLK_F4) switch (selected) {
                case RESUME: leave = true; break;
                case SAVE: state_file(true); leave = true; break;
                case LOAD: state_file(false); leave = true; break;
                case SLOT: slot = (slot + 1) % 4; show(T_SLOT + slot); break;
                case FAST: fast = !fast; show(fast ? T_FAST_ON : T_FAST_OFF); leave = true; break;
                case SHAPE: stretch = !stretch; break;
                case RESET: core.reset(); leave = true; break;
                case QUIT: return false;
            }
        }
        if (toast >= 0 && SDL_TICKS_PASSED(SDL_GetTicks(), toast_until)) toast = -1;
        present(selected);
        SDL_Delay(16);
    }
    // Do not pass the button that closed the menu to the game.
    buttons = 0;
    if (audio) SDL_PauseAudioDevice(audio, 0);
    return true;
}

static SDL_Texture *picture(const char *folder, const char *name) {
    char path[PATH_MAX];
    if (snprintf(path, sizeof path, "%s/%s", folder, name) >= (int)sizeof path) return NULL;
    SDL_Surface *surface = SDL_LoadBMP(path);
    SDL_Texture *texture = surface ? SDL_CreateTextureFromSurface(renderer, surface) : NULL;
    SDL_FreeSurface(surface);
    return texture;
}

static bool open_core(const char *path) {
    void *library = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!library) { fprintf(stderr, "Player: %s\n", dlerror()); return false; }
    const struct { void *slot; const char *name; } symbols[] = {
        {&core.init, "retro_init"}, {&core.deinit, "retro_deinit"}, {&core.run, "retro_run"}, {&core.reset, "retro_reset"},
        {&core.unload, "retro_unload_game"}, {&core.env, "retro_set_environment"}, {&core.video, "retro_set_video_refresh"},
        {&core.sample, "retro_set_audio_sample"}, {&core.batch, "retro_set_audio_sample_batch"}, {&core.poll, "retro_set_input_poll"},
        {&core.state, "retro_set_input_state"}, {&core.info, "retro_get_system_info"}, {&core.av, "retro_get_system_av_info"},
        {&core.port, "retro_set_controller_port_device"}, {&core.load, "retro_load_game"}, {&core.save_state, "retro_serialize"},
        {&core.load_state, "retro_unserialize"}, {&core.state_size, "retro_serialize_size"}, {&core.memory, "retro_get_memory_data"},
        {&core.memory_size, "retro_get_memory_size"},
    };
    for (unsigned i = 0; i < sizeof symbols / sizeof *symbols; i++) {
        void *symbol = dlsym(library, symbols[i].name);
        if (!symbol) { fprintf(stderr, "Player: missing %s\n", symbols[i].name); return false; }
        memcpy(symbols[i].slot, &symbol, sizeof symbol);
    }
    return true;
}

// Return to the library in the same process, which the app runner watches.
static int leave(int code) {
    const char *back = getenv("DIAMOND_LIBRARY");
    if (!back || stopping) return code;
    char number[8];
    snprintf(number, sizeof number, "%d", code);
    if (code) setenv("DIAMOND_PLAY_ERROR", number, 1);
    execl("/usr/bin/python3", "python3", "-B", back, (char *)NULL);
    perror("Player: library");
    return code ? code : 1;
}

int main(int argc, char **argv) {
    // player CORE GAME SAVES SYSTEM ART STEM [option=value ...]
    if (argc < 7) { fprintf(stderr, "usage: player CORE GAME SAVES SYSTEM ART NAME [option=value ...]\n"); return 2; }
    save_dir = argv[3]; system_dir = argv[4]; stem = argv[6];
    if (strchr(stem, '/')) return 2;
    struct sigaction action = {.sa_handler = on_stop};
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGINT, &action, NULL);
    for (int i = 7; i < argc; i++) {
        char *value = strchr(argv[i], '=');
        if (value) { *value++ = 0; set_option(argv[i], value, strlen(value), true); }
    }
    if (!open_core(argv[1])) return leave(3);
    core.env(environment);
    core.video(video); core.sample(sample); core.batch(batch); core.poll(poll_input); core.state(input_state);
    core.init();
    struct retro_system_info info = {0};
    core.info(&info);
    struct retro_game_info game = {.path = argv[2]};
    if (!info.need_fullpath && !(game.data = read_file(argv[2], &game.size))) { fprintf(stderr, "Player: cannot read the game\n"); return leave(4); }
    if (!core.load(&game)) { fprintf(stderr, "Player: the core refused this game\n"); return leave(5); }
    core.av(&av);
    core.port(0, RETRO_DEVICE_JOYPAD);
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_EVENTS)) { fprintf(stderr, "Player: %s\n", SDL_GetError()); return leave(6); }
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "1");
    SDL_DisplayMode mode = {.w = 640, .h = 480};
    SDL_GetCurrentDisplayMode(0, &mode);
    SDL_Window *window = SDL_CreateWindow("Emulators", 0, 0, mode.w, mode.h, SDL_WINDOW_BORDERLESS);
    if (window) renderer = SDL_CreateRenderer(window, -1, 0);
    if (!renderer) { fprintf(stderr, "Player: %s\n", SDL_GetError()); return leave(6); }
    SDL_ShowCursor(SDL_DISABLE);
    menu = picture(argv[5], "menu.bmp"); menu_on = picture(argv[5], "menu-on.bmp"); toasts = picture(argv[5], "toasts.bmp");
    rate = (int)lround(av.timing.sample_rate);
    if (rate > 0 && !SDL_InitSubSystem(SDL_INIT_AUDIO)) {
        SDL_AudioSpec want = {.freq = rate, .format = AUDIO_S16SYS, .channels = 2, .samples = 512};
        audio = SDL_OpenAudioDevice(NULL, 0, &want, NULL, 0);
        if (audio) {
            // Start with a short cushion of silence instead of a race to fill it.
            void *silence = calloc(rate / 16, 4);
            if (silence) SDL_QueueAudio(audio, silence, rate / 16 * 4);
            free(silence);
            SDL_PauseAudioDevice(audio, 0);
        } else fprintf(stderr, "Player: no sound: %s\n", SDL_GetError());
    }
    open_sram();
    toast = T_HINT;
    toast_until = SDL_GetTicks() + 3000;
    double fps = av.timing.fps > 10 && av.timing.fps < 130 ? av.timing.fps : 60;
    double next = SDL_GetTicks();
    Uint32 stored = SDL_GetTicks(), measured = stored;
    unsigned skipped = 0, frames = 0, shown = 0;
    const char *limit = getenv("DIAMOND_PLAYER_FRAMES");  // for tests
    unsigned long remaining = limit ? strtoul(limit, NULL, 10) : 0;
    bool playing = true;
    while (playing && !stopping) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {
            if (event.type == SDL_QUIT) stopping = 1;
            if (event.type != SDL_KEYDOWN && event.type != SDL_KEYUP) continue;
            for (unsigned i = 0; i < sizeof KEYS / sizeof *KEYS; i++) if (KEYS[i].key == event.key.keysym.sym) {
                if (event.type == SDL_KEYDOWN) buttons |= 1u << KEYS[i].button; else buttons &= ~(1u << KEYS[i].button);
            }
        }
        const uint32_t chord = 1u << RETRO_DEVICE_ID_JOYPAD_START | 1u << RETRO_DEVICE_ID_JOYPAD_SELECT;
        if ((buttons & chord) == chord) { playing = menu_loop(); next = SDL_GetTicks(); continue; }
        core.run();
        frames++;
        Uint32 now = SDL_GetTicks();
        if (toast >= 0 && SDL_TICKS_PASSED(now, toast_until)) toast = -1;
        if (!skip) { present(-1); shown++; }
        next += 1000. / fps;
        // Pace against the clock. When the game falls behind, keep its speed
        // and sound and drop up to three pictures in a row instead.
        now = SDL_GetTicks();
        double late = now - next;
        if (fast) { skip = frames % 6 != 0; next = now; }
        else {
            skip = late > 1000. / fps && skipped < 3;
            skipped = skip ? skipped + 1 : 0;
            if (late > 200) next = now;
            else if (late < -1) SDL_Delay((Uint32)-late);
            // The sound card's clock differs slightly from ours. Stay close to it.
            if (audio) {
                Uint32 queued = SDL_GetQueuedAudioSize(audio) / 4;
                if (queued > (Uint32)rate / 8) next += .25;
                else if (queued < (Uint32)rate / 25) next -= .25;
                if (queued > (Uint32)rate / 2) SDL_ClearQueuedAudio(audio);
            }
        }
        if (now - stored > 10000) { store_sram(); stored = now; }
        if (remaining && !--remaining) break;
    }
    Uint32 spent = SDL_GetTicks() - measured;
    if (limit) fprintf(stderr, "Player: frames=%u shown=%u ms=%u drawn=%d size=%ux%u\n", frames, shown, spent, drawn, frame_w, frame_h);
    store_sram();
    core.unload();
    core.deinit();
    SDL_Quit();
    return leave(0);
}
