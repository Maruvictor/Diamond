#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0 OR GPL-2.0-or-later
"""A single-page web browser for the pad.
The J36 runner moves the pointer and sends B as Escape, X as F3 and Y as F2."""
import html
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit

STATE = Path("/tmp/browser-state")
KEYBOARD = Path("/tmp/diamond-ime-request")
SEARCH = "https://lite.duckduckgo.com/lite/?q="
LIBRARY = Path("/opt/diamond/boardgames/index.html")
GAMES = "boardgames://library/"
SCHEMES = ("http", "https", "about", "data", "blob")
START = [["Wikipedia", "https://en.m.wikipedia.org/"], ["OpenStreetMap", "https://www.openstreetmap.org/"],
         ["Project Gutenberg", "https://www.gutenberg.org/"], ["DuckDuckGo", "https://lite.duckduckgo.com/lite/"]]
# Report only that a text field has focus. Page content never leaves the page.
FOCUS = """(() => {
  const editable = e => e && (e.isContentEditable || e.tagName === 'TEXTAREA' ||
    (e.tagName === 'INPUT' && !/^(button|checkbox|color|file|hidden|image|radio|range|reset|submit)$/i.test(e.type)));
  const tell = kind => window.webkit.messageHandlers.field.postMessage(kind);
  addEventListener('focusin', e => editable(e.target) && tell(e.target.type === 'password' ? 'P' : 'T'), true);
  addEventListener('click', e => editable(e.target) && tell(e.target.type === 'password' ? 'P' : 'T'), true);
  addEventListener('focusout', e => editable(e.target) && !editable(e.relatedTarget) && tell('H'), true);
})()"""
STYLE = """body{font:18px 'DejaVu Sans',sans-serif;background:#0e151f;color:#eef2f6;margin:28px}h1{font-size:26px;margin:0 0 18px}
a{display:block;background:#1b2734;color:#eef2f6;text-decoration:none;padding:13px 16px;margin:0 0 8px;border-left:4px solid #7fd4c1}
small{color:#aab8c4;font-size:13px}p{color:#aab8c4;line-height:1.5}"""


def address(text):
    """Turn typed text into a web address, or into a search."""
    text = text.strip()
    parts = urlsplit(text) if "://" in text else None
    if parts:
        return text if parts.scheme.lower() in ("http", "https") and parts.netloc else SEARCH + quote(text)
    host = text.split("/")[0].split(":")[0]
    if text and " " not in text and ("." in host.strip(".") or host == "localhost"):
        return "https://" + text
    return SEARCH + quote(text) if text else ""


def allowed(uri):
    return uri.split(":", 1)[0].lower() in SCHEMES


def in_game(uri):
    """The library uses #map and #boards for its lists and #name for a game."""
    return uri.startswith(GAMES) and uri.partition("#")[2] not in ("", "map", "boards")


class Settings:
    def __init__(self, folder):
        self.path = Path(folder) / "settings.json"
        self.bookmarks, self.scripts, self.zoom = [list(b) for b in START], True, 1.0
        try:
            data = json.loads(self.path.read_text())
            self.bookmarks = [[str(n)[:80], str(u)] for n, u in data["bookmarks"] if allowed(str(u))][:40]
            self.scripts, self.zoom = bool(data["scripts"]), min(2.0, max(.5, float(data["zoom"])))
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def save(self):
        temporary = None
        try:
            fd, temporary = tempfile.mkstemp(dir=self.path.parent)
            with os.fdopen(fd, "w") as file:
                json.dump({"bookmarks": self.bookmarks, "scripts": self.scripts, "zoom": self.zoom}, file)
            os.replace(temporary, self.path)
            return True
        except OSError:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
            return False


def start_page(settings):
    links = "".join(f'<a href="{html.escape(url, True)}">{html.escape(name)}<br><small>{html.escape(url[:70])}</small></a>'
                    for name, url in settings.bookmarks)
    return f"<!doctype html><meta charset=utf-8><title>Start</title><style>{STYLE}</style><h1>Web</h1>{links}<p>Press X to search or enter an address.</p>"


def message_page(title, text):
    return f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title><style>{STYLE}</style><h1>{html.escape(title)}</h1><p>{html.escape(text)}</p>"


def ask_keyboard(kind, path=KEYBOARD):
    """The runner opens (T, P) or closes (H) the on-screen keyboard."""
    try:
        fd, temporary = tempfile.mkstemp(dir=path.parent)
        with os.fdopen(fd, "w") as file:
            file.write(kind)
        os.replace(temporary, path)
    except OSError:
        pass


def main(state=STATE, ready=None, library=None):
    import gi
    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("WebKit", "6.0")
    from gi.repository import Gdk, Gio, GLib, Gtk, WebKit

    settings = Settings(state)
    # Keep the cache in memory-backed storage. Sign-ins stay in private storage.
    session = WebKit.NetworkSession.new(str(state / "data"), "/tmp/home/web-cache") if state.is_dir() else WebKit.NetworkSession.new_ephemeral()
    session.set_itp_enabled(True)
    session.get_cookie_manager().set_accept_policy(WebKit.CookieAcceptPolicy.NO_THIRD_PARTY)
    limits = WebKit.MemoryPressureSettings.new()
    limits.set_memory_limit(380)
    context = WebKit.WebContext(memory_pressure_settings=limits)
    context.set_cache_model(WebKit.CacheModel.DOCUMENT_VIEWER)
    if library:
        # Local pages come from the read-only image and keep their preferences.
        context.get_security_manager().register_uri_scheme_as_secure("boardgames")

        def serve(request):
            if request.get_uri().split("#")[0] != GAMES:
                return request.finish_error(GLib.Error("Not found"))
            data = GLib.Bytes.new(library.read_bytes())
            request.finish(Gio.MemoryInputStream.new_from_bytes(data), data.get_size(), "text/html; charset=utf-8")
        context.register_uri_scheme("boardgames", serve)
    content = WebKit.UserContentManager()
    content.register_script_message_handler("field", "diamond")
    content.add_script(WebKit.UserScript.new_for_world(FOCUS, WebKit.UserContentInjectedFrames.ALL_FRAMES,
                                                       WebKit.UserScriptInjectionTime.START, "diamond", None, None))
    options = WebKit.Settings(hardware_acceleration_policy=WebKit.HardwareAccelerationPolicy.NEVER,
                              enable_webgl=False, enable_smooth_scrolling=False, enable_developer_extras=False,
                              enable_page_cache=False, enable_media_stream=False, enable_webrtc=False,
                              media_playback_requires_user_gesture=True, enable_javascript=settings.scripts)
    view = WebKit.WebView(web_context=context, network_session=session, user_content_manager=content, settings=options,
                          vexpand=True, hexpand=True)
    view.set_zoom_level(settings.zoom)

    window = Gtk.Window(title="Board games" if library else "Web")
    window.set_decorated(False)
    screen = Gdk.Display.get_default().get_monitors().get_item(0).get_geometry()
    window.set_default_size(screen.width, screen.height)
    css = Gtk.CssProvider()
    css.load_from_string("""
        window { background: #0e151f; color: #eef2f6; }
        .bar { background: #1b2734; padding: 3px 8px; }
        entry { background: #0e151f; color: #eef2f6; min-height: 30px; border: 0; box-shadow: none; }
        label { color: #aab8c4; font-size: 12px; }
        button { background: #2f465b; color: #eef2f6; border: 0; min-height: 26px; padding: 1px 10px; box-shadow: none; text-shadow: none; }
        button label { color: inherit; font-size: inherit; }
        progressbar trough, progressbar progress { min-width: 2px; min-height: 3px; border: 0; border-radius: 0; background: #1b2734; }
        progressbar progress { background: #7fd4c1; }
        .menu { background: #0e151f; padding: 14px 60px; }
        .menu button { min-height: 34px; margin-bottom: 5px; font-size: 15px; }
        .menu button:focus { background: #7fd4c1; color: #0e151f; }
    """)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    bar = Gtk.Box(spacing=6, css_classes=["bar"])
    entry = Gtk.Entry(hexpand=True, placeholder_text="Search or enter an address")
    back = Gtk.Button(label="Back", focusable=False)
    more = Gtk.Button(label="Menu", focusable=False)
    for widget in (back, entry, more):
        bar.append(widget)
    progress = Gtk.ProgressBar(opacity=0)
    hint = Gtk.Label(xalign=0, margin_start=12, margin_top=3, margin_bottom=4, ellipsize=3)
    guide = "Stick  Pointer    A  Click    Pad  Scroll    L1/R1  Page    X  Address    Y  Menu    B  Back"
    menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["menu"])
    scroller = Gtk.ScrolledWindow(child=menu, vexpand=True)
    stack = Gtk.Stack()
    stack.add_named(view, "page")
    stack.add_named(scroller, "menu")
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    for widget in (bar, progress, stack, hint):
        column.append(widget)
    bar.set_visible(not library)
    progress.set_visible(not library)
    window.set_child(column)
    hint.set_text(guide)

    def describe():
        uri = view.get_uri() or ""
        hint.set_text(guide if not library else
                      "Stick  Pointer    A  Choose    Pad  Scroll    X  Undo    Y  Full screen    B  Back" if in_game(uri) else
                      "Stick  Pointer    A  Open    Pad  Scroll    X  Search    Y  Map or boards    B  Close" if uri.startswith(GAMES) else
                      "Stick  Pointer    A  Click    Pad  Scroll    B  Back to the games")

    def run(script):
        view.evaluate_javascript(script, -1, None, None, None, None)

    def games_key(key):
        """Shortcuts for the library."""
        uri = view.get_uri() or ""
        local, playing = uri.startswith(GAMES), in_game(uri)
        if key == Gdk.KEY_Escape:
            ask_keyboard("H")
            if playing:
                # WebKit returns keys that a page ignores, so a forwarded Escape
                # could arrive here twice and also close the list.
                run("Play.isFull() ? Play.closeFull() : document.getElementById('back').click()")
            elif local:
                window.close()
            elif view.can_go_back():
                view.go_back()
            else:
                home()
        elif local and key == Gdk.KEY_F2:
            run("""(f => f && !f.hidden ? f.click() : document.getElementById('closef')?.click())(document.getElementById('fullb'))""" if playing else
                "location.hash = document.getElementById('tmap').getAttribute('aria-pressed') === 'true' || location.hash === '#map' ? 'boards' : 'map'")
        elif local and key == Gdk.KEY_F3:
            if playing:
                run("(b => b && !b.disabled && b.click())(document.getElementById('undo'))")
            else:
                view.grab_focus()
                run("scrollTo(0, 0); document.getElementById('q').focus()")
        else:
            return False
        return True

    def note(text):
        hint.set_text(text)
        GLib.timeout_add_seconds(5, lambda: describe() and False)

    def page():
        stack.set_visible_child_name("page")
        view.grab_focus()

    def home():
        page()
        if library:
            view.load_uri(GAMES + "#boards")
        else:
            view.load_html(start_page(settings), None)

    def go(text):
        ask_keyboard("H")
        page()
        if address(text):
            view.load_uri(address(text))

    def go_back():
        if stack.get_visible_child_name() == "menu" or entry.has_focus() or (window.get_focus() is not None and window.get_focus().get_ancestor(Gtk.Entry)):
            ask_keyboard("H")
            page()
        elif view.is_loading():
            view.stop_loading()
        elif view.can_go_back():
            view.go_back()
        elif entry.get_text():
            home()
        else:
            window.close()

    def bookmark():
        uri, title = view.get_uri() or "", view.get_title() or ""
        known = [b for b in settings.bookmarks if b[1] == uri]
        if known:
            settings.bookmarks.remove(known[0])
        elif uri.startswith("http"):
            settings.bookmarks.insert(0, [title[:80] or uri[:80], uri])
        page()
        note(("Bookmark removed" if known else "Bookmark added") if settings.save() else "Private storage is unavailable")

    def zoom(step):
        settings.zoom = min(2.0, max(.5, round(settings.zoom + step, 1)))
        view.set_zoom_level(settings.zoom)
        settings.save()
        note(f"Page size {settings.zoom:.0%}")

    def scripts():
        settings.scripts = not settings.scripts
        options.set_enable_javascript(settings.scripts)
        settings.save()
        page()
        view.reload()
        note("JavaScript on" if settings.scripts else "JavaScript off. Pages load faster, but some will not work.")

    def clear():
        def done(manager, result):
            try:
                manager.clear_finish(result)
                note("Sign-ins, cookies and history data cleared")
            except GLib.Error:
                note("Some data could not be cleared")
        session.get_website_data_manager().clear(WebKit.WebsiteDataTypes.ALL, 0, None, done)
        home()

    def open_menu():
        if stack.get_visible_child_name() == "menu":
            return page()
        while menu.get_first_child():
            menu.remove(menu.get_first_child())
        known = any(b[1] == view.get_uri() for b in settings.bookmarks)
        for label, action in (("Start page and bookmarks", home), ("Remove bookmark" if known else "Add bookmark", bookmark),
                              ("Reload", lambda: (page(), view.reload())), ("Larger page", lambda: zoom(.1)), ("Smaller page", lambda: zoom(-.1)),
                              ("Turn JavaScript off" if settings.scripts else "Turn JavaScript on", scripts),
                              ("Clear sign-ins and browsing data", clear), ("Close Web", window.close)):
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda b, action=action: action())
            menu.append(button)
        stack.set_visible_child_name("menu")
        menu.get_first_child().grab_focus()

    def edit_address():
        page()
        entry.grab_focus()
        entry.select_region(0, -1)
        ask_keyboard("T")

    def pressed(controller, key, code, modifiers):
        if library and key in (Gdk.KEY_Escape, Gdk.KEY_F2, Gdk.KEY_F3):
            return games_key(key)
        action = {Gdk.KEY_Escape: go_back, Gdk.KEY_F3: edit_address, Gdk.KEY_F2: open_menu}.get(key)
        if action:
            action()
        return bool(action)

    keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
    keys.connect("key-pressed", pressed)
    window.add_controller(keys)
    click = Gtk.GestureClick(propagation_phase=Gtk.PropagationPhase.CAPTURE)
    click.connect("released", lambda *a: ask_keyboard("T"))
    entry.add_controller(click)
    entry.connect("activate", lambda e: go(e.get_text()))
    back.connect("clicked", lambda b: go_back())
    more.connect("clicked", lambda b: open_menu())
    content.connect("script-message-received::field", lambda m, value: ask_keyboard(value.to_string()) if value.to_string() in ("T", "P", "H") else None)

    def loading(*args):
        value = view.get_estimated_load_progress()
        progress.set_fraction(value if view.is_loading() else 0)
        progress.set_opacity(view.is_loading())  # keep its space

    def moved(*args):
        uri = view.get_uri() or ""
        entry.set_text(uri if uri.startswith("http") else "")
        if library:
            describe()

    def decide(v, decision, kind):
        if kind == WebKit.PolicyDecisionType.RESPONSE:
            if decision.is_mime_type_supported():
                return False
            decision.ignore()
            note("Downloads are not supported yet")
            return True
        request = decision.get_navigation_action().get_request().get_uri()
        if not allowed(request) and not (library and request.split("#")[0] == GAMES):
            decision.ignore()
            return True
        if kind == WebKit.PolicyDecisionType.NEW_WINDOW_ACTION:
            decision.ignore()
            view.load_uri(request)
            return True
        return False

    def failed(v, event, uri, error):
        if error.matches(WebKit.network_error_quark(), WebKit.NetworkError.CANCELLED) or error.matches(WebKit.policy_error_quark(), WebKit.PolicyError.FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE):
            return False
        view.load_alternate_html(message_page("Page not available", f"{error.message}. Check Wi-Fi in Settings, then press Y and choose Reload."), uri, None)
        return True

    def unsafe(v, uri, certificate, errors):
        view.load_alternate_html(message_page("Connection is not secure", "The site could not prove its identity, so the page was not opened. "
                                              "If this happens on every site, check the date and time in Settings."), uri, None)
        return True

    def crashed(v, reason):
        text = "It used too much memory. Turning JavaScript off in the menu can help." if reason == WebKit.WebProcessTerminationReason.EXCEEDED_MEMORY_LIMIT else "The page stopped working."
        view.load_html(message_page("This page was closed", text), None)

    view.connect("notify::estimated-load-progress", loading)
    view.connect("notify::is-loading", loading)
    view.connect("notify::uri", moved)
    view.connect("decide-policy", decide)
    view.connect("permission-request", lambda v, request: request.deny() or True)
    view.connect("load-failed", failed)
    view.connect("load-failed-with-tls-errors", unsafe)
    view.connect("web-process-terminated", crashed)
    session.connect("download-started", lambda s, download: download.cancel())

    loop = GLib.MainLoop()
    window.connect("close-request", lambda w: loop.quit())
    window.fullscreen()
    window.present()
    home()
    if ready:
        ready(locals())
    loop.run()


if __name__ == "__main__":
    # WebKit's own page sandbox stays on. It refuses to start pages without it.
    if os.environ.pop("WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS", None):
        print("Web: ignoring a request to turn the page sandbox off", file=sys.stderr)
    main(library=LIBRARY if sys.argv[1:] == ["--board-games"] else None)
