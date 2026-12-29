"""Render a live ChatGPT turn inside the Noctalia results area on Hyprland."""
import ctypes
import fcntl
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit

DATA = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "noctalia-chatgpt"
LIB = DATA / "gtk/usr/lib"
if (LIB / "libgtk-layer-shell.so.0").exists():
    ctypes.CDLL(str(LIB / "libgtk-layer-shell.so.0"))
    os.environ["GI_TYPELIB_PATH"] = str(LIB / "girepository-1.0") + ":" + os.getenv("GI_TYPELIB_PATH", "")

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell as Layer, WebKit2

ROOT = Path(GLib.get_user_runtime_dir()) / "noctalia-chatgpt"
URL = "https://chatgpt.com/"
SCRIPT = Path(__file__).with_name("composer.js").read_text()
STYLE = Path(__file__).with_name("answer.css").read_text()
PRESENT = Path(__file__).with_name("answer.js").read_text()


def install_mask(view):
    # Never map a surface that has painted the unfiltered page. Setup uses a
    # separate WebView without this stylesheet.
    view.set_background_color(Gdk.RGBA(0, 0, 0, 1))
    view.get_user_content_manager().add_style_sheet(WebKit2.UserStyleSheet.new(
        STYLE, WebKit2.UserContentInjectedFrames.TOP_FRAME, WebKit2.UserStyleLevel.USER, None, None))


def report(title, detail, finished=False, icon="brand-openai", ready=False):
    print(json.dumps(dict(title=title, detail=detail, finished=finished, icon=icon, ready=ready)), flush=True)


def web_context():
    cache = Path(GLib.get_user_cache_dir()) / "noctalia-chatgpt"
    for directory in [DATA, cache]:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    manager = WebKit2.WebsiteDataManager(base_data_directory=str(DATA), base_cache_directory=str(cache))
    manager.get_cookie_manager().set_persistent_storage(
        str(DATA / "cookies.sqlite"), WebKit2.CookiePersistentStorage.SQLITE)
    return WebKit2.WebContext.new_with_website_data_manager(manager)


def setup(view):
    window = Gtk.Window(title="ChatGPT setup")
    window.set_default_size(760, 620)
    bar = Gtk.HeaderBar(show_close_button=True, title="chatgpt.com",
                        subtitle="Choose GPT-6.2 Sol and Instant, then close this window.")
    window.set_titlebar(bar)
    window.add(view)
    view.connect("notify::uri", lambda v, _: bar.set_title(urlsplit(v.get_uri() or "").netloc))
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    view.load_uri(URL)
    Gtk.main()


def command(*args):
    return json.loads(subprocess.check_output(args, timeout=2))


def panel():
    state = command("noctalia", "msg", "status")
    if state.get("locked") or state.get("activePanelId") != "launcher":
        return None
    outputs = {o["name"]: o for o in command("hyprctl", "-j", "monitors")}
    for name, layers in command("hyprctl", "-j", "layers").items():
        for item in layers["levels"]["3"]:
            if item["namespace"] == "noctalia-panel" and name in outputs:
                return outputs[name], item
    return None


def place(window, location):
    output, rect = location
    display = Gdk.Display.get_default()
    monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
    monitor = next(m for m in monitors if (m.get_geometry().x, m.get_geometry().y) == (output["x"], output["y"]))
    # Full launcher layout. Leave navigation, the native status row and input uncovered.
    scale = rect["h"] / 774
    left, top, bottom = (round(n * scale) for n in (41, 155, 140))
    x = rect["x"] - output["x"] + left
    y = rect["y"] - output["y"] + top
    Layer.init_for_window(window)
    Layer.set_namespace(window, "noctalia-chatgpt-answer")
    Layer.set_monitor(window, monitor)
    Layer.set_layer(window, Layer.Layer.OVERLAY)
    Layer.set_keyboard_mode(window, Layer.KeyboardMode.NONE)
    Layer.set_exclusive_zone(window, -1)
    for edge, offset in ((Layer.Edge.TOP, y), (Layer.Edge.LEFT, x)):
        Layer.set_anchor(window, edge, True)
        Layer.set_margin(window, edge, offset)
    window.set_size_request(rect["w"] - 2 * left, rect["h"] - top - bottom)


class Result:
    def __init__(self, view, path, location):
        self.path = path
        self.view = view
        self.window = Gtk.Window()
        place(self.window, location)
        self.location = location
        self.model = None
        self.visible = False
        self.finished = False
        self.waiting = False
        self.check_started = None
        self.deadline = time.monotonic() + 18
        self.delivery = path.with_suffix(".send")
        self.ready = False
        self.composer = None
        self.host = Gtk.OffscreenWindow()
        self.host.set_default_size(*self.window.get_size_request())
        view.get_settings().set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
        install_mask(view)
        self.host.add(view)
        self.host.show_all()
        view.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        view.connect("scroll-event", self.scroll)
        view.connect("load-failed", self.failed)
        view.connect("web-process-terminated", lambda *_: self.close("Web engine stopped"))
        view.connect("context-menu", lambda *_: True)
        view.connect("decide-policy", self.navigation)
        self.watch = socket.socket(socket.AF_UNIX)
        self.watch.connect(str(ROOT.parent / "hypr" / os.environ["HYPRLAND_INSTANCE_SIGNATURE"] / ".socket2.sock"))
        GLib.io_add_watch(self.watch, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, self.events)
        GLib.timeout_add(200, self.watchdog)
        GLib.timeout_add(50, self.poll)

    def scroll(self, view, event):
        # The launcher's input keeps keyboard focus. Route vertical gestures
        # straight to the reply, bypassing the site's transcript scroller.
        if not self.visible or self.finished:
            return False
        if event.direction == Gdk.ScrollDirection.SMOOTH:
            valid, dx, dy = event.get_scroll_deltas()
            if not valid or not dy or abs(dx) > abs(dy):
                return False
            distance = dy * 48
        elif event.direction in (Gdk.ScrollDirection.DOWN, Gdk.ScrollDirection.UP):
            distance = 80 if event.direction == Gdk.ScrollDirection.DOWN else -80
        else:
            return False
        view.evaluate_javascript(
            f"document.querySelector('[data-noctalia-answer]')?.scrollBy(0, {distance})",
            -1, "noctalia", None, None, None)
        return True

    def events(self, sock, condition):
        events = sock.recv(65536)
        if not events or b"closelayer>>noctalia-panel" in events or b"openlayer>>noctalia-panel" in events:
            self.close()
            return False
        return True

    def close(self, title="Ask ChatGPT", detail="Press Enter to return to your question."):
        if not self.finished:
            self.finished = True
            report(title, detail, True)
            Gtk.main_quit()
        return False

    def navigation(self, view, decision, kind):
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            action = decision.get_navigation_action()
            if action.get_navigation_type() == WebKit2.NavigationType.LINK_CLICKED:
                decision.ignore()
                return True
        return False

    def failed(self, view, event, uri, error):
        if not self.visible:
            self.close("ChatGPT did not load", "Check your connection and press Enter to go back.")
        return True

    def watchdog(self):
        if self.finished or not self.path.exists():
            return self.close()
        if self.visible:
            return True
        if time.monotonic() > self.deadline:
            if self.ready and self.composer is None:
                return self.close()
            if self.model:
                return self.close("No reply appeared", "ChatGPT may have reached a limit. No automatic retry.")
            return self.close("ChatGPT needs attention", "Use Sign in or change model to check access.")
        return True

    def poll(self):
        if self.finished or self.visible:
            return False
        # A response may already be streaming during page loads.
        if self.waiting or not self.view.get_uri() or (not self.model and self.view.is_loading()):
            return True
        if not self.path.exists():
            return self.close()
        if self.composer is None:
            # The marker is empty for the entire session. Only Enter creates
            # the separate, atomically published file containing the question.
            if self.delivery.exists():
                try:
                    question = self.delivery.read_text().strip()
                except FileNotFoundError:
                    return self.close()
                self.delivery.unlink(missing_ok=True)
                if not question or not self.path.exists():
                    return self.close()
                self.composer = SCRIPT + "(" + json.dumps(question) + ")"
                self.deadline = time.monotonic() + 18
                self.check_started = None
            elif self.ready:
                return True
        # Poll faster only while advancing the short picker and send steps.
        sending = self.composer is not None and not self.model
        GLib.timeout_add(12 if sending else 50, self.poll)
        script = PRESENT if self.model else (self.composer or SCRIPT + "(null)")
        self.waiting = True
        self.view.evaluate_javascript(script, -1, "noctalia", None, None, self.checked)
        return False

    def checked(self, view, result):
        self.waiting = False
        if self.finished or not self.path.exists():
            return
        try:
            value = view.evaluate_javascript_finish(result)
        except GLib.Error:
            return
        if self.model:
            if value.to_boolean():
                self.show()
            return
        state = value.to_string()
        if state == "ready":
            self.ready = True
            self.deadline = time.monotonic() + 90
            report("Ready", "Press Enter to send", ready=True)
        elif state in ("guest", "sol"):
            self.model = "Free · Signed out" if state == "guest" else "GPT-6.2 Sol · Instant"
            self.deadline = time.monotonic() + 50
            report("Waiting for ChatGPT…", self.model + "   ·   Enter to cancel", icon="loader")
        elif state == "wrong-model":
            self.close("No question sent", "Choose GPT-6.2 Sol and Instant in setup, or sign out to use Free.")
        elif state in ("choose", "checking", "dialog"):
            if self.check_started is None:
                self.check_started = time.monotonic()
                report("Checking ChatGPT model…", "Press Enter to cancel", icon="loader")
            elif time.monotonic() - self.check_started > 4:
                if state == "dialog":
                    self.close("ChatGPT needs attention", "Open setup to review the prompt from ChatGPT.")
                else:
                    self.close("Could not verify GPT-6.2 Sol Instant", "No question sent. Check the model in setup.")
        elif state == "filled":
            self.check_started = None
        elif state in ("draft", "other"):
            self.close("No question sent", "Check your chat session in setup.")

    def show(self):
        try:
            current = panel()
        except (OSError, subprocess.SubprocessError, ValueError):
            current = None
        if not current or current[1]["address"] != self.location[1]["address"]:
            return self.close()
        self.visible = True
        self.host.remove(self.view)
        self.window.add(self.view)
        self.window.show_all()
        report("ChatGPT", self.model + "   ·   Scroll over the answer   ·   Enter to go back")

    def run(self):
        self.view.load_uri(URL)
        Gtk.main()
        self.watch.close()
        self.window.destroy()
        self.host.destroy()


def main(arg):
    os.umask(0o077)
    GLib.set_prgname("NoctaliaLauncherChat")
    ROOT.mkdir(mode=0o700, exist_ok=True)
    path = None if arg == "--setup" else Path(arg)
    if path and (path.parent != ROOT or not path.name.startswith("ask-")):
        return
    try:
        if path:
            if not path.exists():
                return
            location = panel()
            if not location:
                report("Ask ChatGPT", "", True)
                return
        with (ROOT / "session.lock").open("w") as lock:
            # Let a just-cancelled warmup release the profile before setup
            # or a replacement request opens it.
            until = time.monotonic() + 1
            while True:
                if path and not path.exists():
                    return
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= until:
                        report("ChatGPT is already open", "Close setup or the previous answer first.", True)
                        return
                    time.sleep(0.05)
            view = WebKit2.WebView.new_with_context(web_context())
            if path:
                Result(view, path, location).run()
            else:
                setup(view)
    except Exception as exc:
        report("ChatGPT could not start", type(exc).__name__ + " · Check your launcher and WebKit.", True)
    finally:
        if path:
            path.unlink(missing_ok=True)
            path.with_suffix(".send").unlink(missing_ok=True)


if __name__ == "__main__":
    main(sys.argv[1])
