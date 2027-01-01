"""Render a live web chat turn inside the Noctalia results area on Hyprland."""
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

from sites import CHATGPT, SITES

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
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell as Layer, WebKit2

ROOT = Path(GLib.get_user_runtime_dir()) / "noctalia-chatgpt"
URL = CHATGPT.url
SCRIPT = CHATGPT.composer
STYLE = Path(__file__).with_name("answer.css").read_text()
PRESENT = Path(__file__).with_name("answer.js").read_text()


def install_mask(view, site=CHATGPT):
    # Never map a surface that has painted the unfiltered page. Setup uses a
    # separate WebView without this stylesheet.
    # Keep the isolated world alive between asynchronous evaluations.
    view.get_user_content_manager().add_script(WebKit2.UserScript.new_for_world(
        site.bootstrap, WebKit2.UserContentInjectedFrames.TOP_FRAME,
        WebKit2.UserScriptInjectionTime.START, "noctalia", None, None))
    view.set_background_color(Gdk.RGBA(0, 0, 0, 1))
    view.get_user_content_manager().add_style_sheet(WebKit2.UserStyleSheet.new(
        STYLE, WebKit2.UserContentInjectedFrames.TOP_FRAME, WebKit2.UserStyleLevel.USER, None, None))


def report(title, detail, finished=False, icon=None, ready=False):
    print(json.dumps(dict(title=title, detail=detail, finished=finished, icon=icon, ready=ready)), flush=True)


def web_context(site=CHATGPT):
    # Never share the selected site's cookies or storage with another provider.
    data = DATA.with_name("noctalia-" + site.key)
    cache = Path(GLib.get_user_cache_dir()) / ("noctalia-" + site.key)
    for directory in [data, cache]:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    manager = WebKit2.WebsiteDataManager(base_data_directory=str(data), base_cache_directory=str(cache))
    manager.get_cookie_manager().set_persistent_storage(
        str(data / "cookies.sqlite"), WebKit2.CookiePersistentStorage.SQLITE)
    return WebKit2.WebContext.new_with_website_data_manager(manager)


def setup(view, site=CHATGPT):
    window = Gtk.Window(title=site.name + " setup")
    window.set_default_size(760, 620)
    subtitle = ("Choose GPT-6.2 Sol and Instant, then close this window." if site == CHATGPT
                else "Sign in if needed, then close this window and return to the launcher.")
    bar = Gtk.HeaderBar(show_close_button=True, title=urlsplit(site.url).netloc, subtitle=subtitle)
    window.set_titlebar(bar)
    window.add(view)
    view.connect("notify::uri", lambda v, _: bar.set_title(urlsplit(v.get_uri() or "").netloc))
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    view.load_uri(site.url)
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
    # Match the launcher footprint with room for a header and follow-up field.
    scale = rect["h"] / 774
    left, top, bottom = (round(n * scale) for n in (41, 42, 42))
    x = rect["x"] - output["x"] + left
    y = rect["y"] - output["y"] + top
    Layer.init_for_window(window)
    Layer.set_namespace(window, "noctalia-chatgpt-answer")
    Layer.set_monitor(window, monitor)
    Layer.set_layer(window, Layer.Layer.OVERLAY)
    Layer.set_keyboard_mode(window, Layer.KeyboardMode.EXCLUSIVE)
    Layer.set_exclusive_zone(window, -1)
    for edge in (Layer.Edge.TOP, Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT):
        Layer.set_anchor(window, edge, True)
    window.set_visual(window.get_screen().get_rgba_visual())
    window.set_app_paintable(True)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, name="chat")
    box.set_size_request(rect["w"] - 2 * left, rect["h"] - top - bottom)
    box.set_halign(Gtk.Align.START)
    box.set_valign(Gtk.Align.START)
    box.set_margin_start(x)
    box.set_margin_top(y)
    css = Gtk.CssProvider()
    css.load_from_data(b"#chat { background: #191919; color: white; border: 1px solid #555;"
                       b" border-radius: 18px; padding: 14px; }")
    box.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    window.add(box)
    return box


class Result:
    def __init__(self, view, path, location, site=CHATGPT):
        self.site = site
        self.script = site.composer
        self.path = path
        self.view = view
        self.window = Gtk.Window()
        self.box = place(self.window, location)
        self.turn = 0
        self.pending = False
        self.window.connect("key-press-event", self.key)
        self.window.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.window.connect("button-press-event", self.click)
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
        self.host.set_default_size(self.box.get_size_request()[0], self.box.get_size_request()[1] - 110)
        view.get_settings().set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
        install_mask(view, site)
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

    def key(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        modifiers = event.state & Gtk.accelerator_get_default_mod_mask()
        if (Gdk.keyval_to_lower(event.keyval) == Gdk.KEY_c and
                modifiers == (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK)):
            self.copy_reply()
            return True
        return False

    def copy_reply(self, *_):
        if not self.visible or self.finished or not self.copy_button.get_sensitive():
            return
        turn = self.turn

        def copied(view, result):
            try:
                text = view.evaluate_javascript_finish(result).to_string()
            except GLib.Error:
                text = ""
            if self.finished or self.turn != turn or not self.visible:
                return
            has_text = bool(text.strip())
            if has_text:
                clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
                clipboard.set_text(text, -1)
                clipboard.store()
            self.copy_button.set_label("Copied" if has_text else "No text")
            if self.copy_timeout:
                GLib.source_remove(self.copy_timeout)
            self.copy_timeout = GLib.timeout_add(1500, self.reset_copy)

        self.view.evaluate_javascript(
            'globalThis.noctaliaReply?.text() || ""', -1, "noctalia", None, None, copied)

    def reset_copy(self):
        self.copy_button.set_label("Copy")
        self.copy_timeout = None
        return GLib.SOURCE_REMOVE

    def click(self, window, event):
        rect = self.box.get_allocation()
        x, y = event.x_root, event.y_root
        if not (rect.x <= x < rect.x + rect.width and rect.y <= y < rect.y + rect.height):
            self.close()
        return False

    def follow_up(self, *_):
        question = self.entry.get_text().strip()
        if self.finished or self.pending or not self.entry.get_editable() or not question:
            return
        self.pending = True
        self.turn += 1
        self.model = None
        self.composer = self.script + "(" + json.dumps(question) + f", {self.turn})"
        self.check_started = None
        self.deadline = time.monotonic() + 18
        self.label.set_text("Sending follow-up…")
        self.copy_button.set_label("Copy")
        self.entry.set_editable(False)
        self.send.set_sensitive(False)
        GLib.timeout_add(12, self.poll)

    def scroll(self, view, event):
        # Route vertical gestures to the reply, bypassing the site's transcript scroller.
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
        if not events or b"openlayer>>noctalia-panel" in events or (
                not self.visible and b"closelayer>>noctalia-panel" in events):
            self.close()
            return False
        return True

    def close(self, title=None, detail="Press Enter to return to your question."):
        default = "Ask " + self.site.name
        title = title or default
        if self.visible and title != default and not self.finished:
            self.pending = False
            self.label.set_text(title + " · " + detail)
            self.entry.set_editable(False)
            self.send.set_sensitive(False)
            return False
        if not self.finished:
            self.finished = True
            if not self.visible:
                report(title, detail, True)
            Gtk.main_quit()
        return False

    def navigation(self, view, decision, kind):
        if kind not in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                        WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        action = decision.get_navigation_action()
        if action.get_navigation_type() != WebKit2.NavigationType.LINK_CLICKED:
            return False
        uri = action.get_request().get_uri()
        decision.ignore()
        if self.visible and not self.finished and action.is_user_gesture():
            try:
                target = urlsplit(uri)
                if target.scheme in ("http", "https") and target.hostname:
                    Gio.AppInfo.launch_default_for_uri(uri, None)
            except (GLib.Error, ValueError):
                self.label.set_text("Could not open the link in your browser")
        return True

    def failed(self, view, event, uri, error):
        if not self.visible:
            self.close(self.site.name + " did not load", "Check your connection and press Enter to go back.")
        return True

    def watchdog(self):
        if self.finished or (not self.visible and not self.path.exists()):
            return self.close()
        if self.visible and not self.pending:
            return True
        if time.monotonic() > self.deadline:
            if self.ready and self.composer is None:
                return self.close()
            if self.model:
                return self.close("No reply appeared", self.site.name + " may have reached a limit. No automatic retry.")
            return self.close(self.site.name + " needs attention", "Use Sign in or change model to check access.")
        return True

    def poll(self):
        if self.finished or (self.visible and not self.pending):
            return False
        # A response may already be streaming during page loads.
        if self.waiting or not self.view.get_uri() or (not self.model and self.view.is_loading()):
            return True
        if not self.visible and not self.path.exists():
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
                self.composer = self.script + "(" + json.dumps(question) + ")"
                self.deadline = time.monotonic() + 18
                self.check_started = None
            elif self.ready:
                return True
        # Poll faster only while advancing the short picker and send steps.
        sending = self.composer is not None and not self.model
        self.poll_timer = GLib.timeout_add(12 if sending else 50, self.poll)
        script = PRESENT if self.model else (self.composer or self.script + "(null)")
        self.waiting = True
        self.view.evaluate_javascript(script, -1, "noctalia", None, None, self.checked)
        return False

    def checked(self, view, result):
        self.waiting = False
        if self.finished or (not self.visible and not self.path.exists()):
            return
        try:
            value = view.evaluate_javascript_finish(result)
        except GLib.Error:
            return
        if self.model:
            if value.to_boolean():
                GLib.source_remove(self.poll_timer)
                self.show()
            return
        state = value.to_string()
        if state == "busy":
            # The page refused this follow-up before advancing its turn.
            self.turn -= 1
            GLib.source_remove(self.poll_timer)
            self.pending = False
            self.entry.set_editable(True)
            self.label.set_text("Still writing · Press Enter again when the reply is complete")
            self.send.set_sensitive(True)
        elif state == "ready":
            self.ready = True
            self.deadline = time.monotonic() + 90
            report("Ready", "Press Enter to send", ready=True)
        elif state == "setup":
            self.close(self.site.name + " needs setup", "Choose Sign in or change model. No question sent.")
        elif state in ("guest", "sol", "web"):
            self.model = {"guest": "Free · Signed out", "sol": "GPT-6.2 Sol · Instant", "web": "Web"}[state]
            self.deadline = time.monotonic() + 50
            if self.visible:
                self.entry.set_text("")
                self.entry.set_editable(True)
                self.entry.grab_focus()
                self.label.set_text(f"Waiting for {self.site.name}…")
            else:
                report(f"Waiting for {self.site.name}…", self.model + "   ·   Escape to close", icon="loader")
        elif state == "wrong-model":
            self.close("No question sent", "Choose GPT-6.2 Sol and Instant in setup, or sign out to use Free.")
        elif state in ("choose", "checking", "dialog"):
            if self.check_started is None:
                self.check_started = time.monotonic()
                if self.visible:
                    self.label.set_text(f"Checking {self.site.name}…")
                else:
                    report(f"Checking {self.site.name}…", "Escape to close", icon="loader")
            elif time.monotonic() - self.check_started > 4:
                if state == "dialog":
                    self.close(self.site.name + " needs attention", "Open setup to review the prompt from " + self.site.name + ".")
                else:
                    self.close("Could not verify GPT-6.2 Sol Instant", "No question sent. Check the model in setup.")
        elif state == "filled":
            self.check_started = None
        elif state in ("draft", "other"):
            self.close("No question sent", "Check your chat session in setup.")

    def show(self):
        if self.visible:
            self.pending = False
            self.label.set_text(self.site.name + "  ·  " + self.model)
            self.send.set_sensitive(True)
            return
        try:
            current = panel()
        except (OSError, subprocess.SubprocessError, ValueError):
            current = None
        if not current or current[1]["address"] != self.location[1]["address"]:
            return self.close()
        # Noctalia grabs pointer input for its own surfaces. Release that
        # grab before accepting clicks and scrolling in our chat surface.
        self.visible = True
        self.host.remove(self.view)
        self.view.set_can_focus(False)
        header = Gtk.Box(spacing=8)
        self.label = Gtk.Label(label=self.site.name + "  ·  " + self.model, xalign=0, wrap=True)
        header.pack_start(self.label, True, True, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.BUTTON)
        close.connect("clicked", lambda *_: self.close())
        header.pack_end(close, False, False, 0)
        self.copy_button = Gtk.Button(label="Copy")
        self.copy_button.set_tooltip_text("Copy latest reply (Ctrl+Shift+C)")
        self.copy_button.set_focus_on_click(False)
        self.copy_button.connect("clicked", self.copy_reply)
        self.copy_timeout = None
        header.pack_end(self.copy_button, False, False, 0)
        self.box.pack_start(header, False, False, 0)
        self.box.pack_start(self.view, True, True, 0)
        footer = Gtk.Box(spacing=8)
        self.entry = Gtk.Entry(placeholder_text="Ask a follow-up…")
        self.entry.connect("activate", self.follow_up)
        self.send = Gtk.Button(label="Send")
        self.send.connect("clicked", self.follow_up)
        self.send.bind_property("sensitive", self.copy_button, "sensitive")
        footer.pack_start(self.entry, True, True, 0)
        footer.pack_end(self.send, False, False, 0)
        self.box.pack_end(footer, False, False, 0)
        try:
            subprocess.run(["noctalia", "msg", "panel-close", "launcher"],
                           stdout=subprocess.DEVNULL, timeout=2, check=True)
        except (OSError, subprocess.SubprocessError):
            self.visible = False
            return self.close("Could not open the chat panel", "Press Enter to go back.")
        self.window.show_all()
        self.entry.grab_focus()

    def run(self):
        self.view.load_uri(self.site.url)
        Gtk.main()
        self.watch.close()
        self.window.destroy()
        self.host.destroy()


def main(arg, site=CHATGPT):
    os.umask(0o077)
    GLib.set_prgname("NoctaliaLauncherChat")
    ROOT.mkdir(mode=0o700, exist_ok=True)
    path = None if arg == "--setup" else Path(arg)
    if path and (path.parent != ROOT or not path.name.startswith(f"ask-{site.key}-")):
        return
    try:
        if path:
            if not path.exists():
                return
            location = panel()
            if not location:
                report("Ask " + site.name, "", True)
                return
        lock_name = "session.lock" if site == CHATGPT else site.key + ".lock"
        with (ROOT / lock_name).open("w") as lock:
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
                        report(site.name + " is already open", "Close setup or the previous answer first.", True)
                        return
                    time.sleep(0.05)
            view = WebKit2.WebView.new_with_context(web_context(site))
            if path:
                Result(view, path, location, site).run()
            else:
                setup(view, site)
    except Exception as exc:
        report(site.name + " could not start", type(exc).__name__ + " · Check your launcher and WebKit.", True)
    finally:
        if path:
            path.unlink(missing_ok=True)
            path.with_suffix(".send").unlink(missing_ok=True)


if __name__ == "__main__":
    main(sys.argv[1], SITES[sys.argv[2]] if len(sys.argv) > 2 else CHATGPT)
