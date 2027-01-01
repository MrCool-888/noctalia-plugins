"""Exercise real WebKit against offline, synthetic composer controls only."""
import json
from pathlib import Path
from urllib.parse import urljoin
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import webchat as w
from webchat import GLib, Gtk, WebKit2


class Composer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.win = Gtk.OffscreenWindow()
        cls.win.set_default_size(858, 479)
        cls.view = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
        cls.view.get_settings().set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
        w.install_mask(cls.view)
        cls.win.add(cls.view)
        cls.win.show_all()

    @classmethod
    def tearDownClass(cls):
        cls.win.destroy()

    def exercise(self, model, effort, draft="", url=w.URL):
        html = f"""<form onsubmit="return false">
        <button>{model}</button><button>{effort}</button>
        <textarea id="prompt-textarea">{draft}</textarea>
        <button type="button" data-testid="send-button"
            onclick="this.dataset.clicks = Number(this.dataset.clicks || 0) + 1">Send</button>
        </form><p>GPT-6.2 Sol Instant</p>"""
        question = 'Hello "🌎" & \x3cscript>title\x3c/script>'
        attempt = w.SCRIPT + "(" + json.dumps(question) + ")"
        script = f"""(() => {{
            const ask = () => {attempt};
            return JSON.stringify([ask(), ask(), ask(),
                document.querySelector('textarea').value,
                document.querySelector('[data-testid]').dataset.clicks || '0']);
        }})()"""
        return self.evaluate(html, script, url), question

    def evaluate(self, html, script, url=w.URL):
        results = []
        loop = GLib.MainLoop()

        def done(view, result):
            try:
                results.append(json.loads(view.evaluate_javascript_finish(result).to_string()))
            finally:
                loop.quit()

        listener = None
        if html is None:
            self.view.evaluate_javascript(script, -1, "noctalia", None, None, done)
        else:
            def loaded(view, event):
                if event == WebKit2.LoadEvent.FINISHED:
                    view.evaluate_javascript(script, -1, "noctalia", None, None, done)

            listener = self.view.connect("load-changed", loaded)
            self.view.load_html(html, url)
        timeout = GLib.timeout_add_seconds(5, loop.quit)
        loop.run()
        if listener is not None:
            self.view.disconnect(listener)
        if results:
            GLib.source_remove(timeout)
        self.assertTrue(results)
        return results[0]

    def test_answer_mask_starts_closed_and_reveals_only_answer(self):
        page = """<main>
          <button id="composer-control">Composer</button>
          <div data-message-role="user">Current question</div>
          <div data-message-role="assistant" id="answer">Current answer</div>
          <div data-message-role="user" id="later-user">Later question</div>
          <div data-message-role="assistant" id="later-answer">Later answer</div>
        </main>"""
        script = """(() => {
          const style = element => getComputedStyle(element).visibility;
          const before = getComputedStyle(document.documentElement).opacity;
          const shown = """ + w.PRESENT + """;
          const first = [shown, getComputedStyle(document.documentElement).opacity,
            style(document.querySelector('[data-noctalia-answer]')), style(document.querySelector('#composer-control')),
            style(document.querySelector('#later-user')), style(document.querySelector('#later-answer'))];
          const added = document.createElement('div');
          added.id = 'dynamic-user'; added.dataset.messageRole = 'user'; added.textContent = 'New question';
          document.querySelector('main').append(added);
          const addedAnswer = document.createElement('div');
          addedAnswer.id = 'dynamic-answer'; addedAnswer.dataset.messageRole = 'assistant';
          addedAnswer.textContent = 'Another answer'; document.querySelector('main').append(addedAnswer);
          const addedControl = document.createElement('button');
          addedControl.id = 'dynamic-control'; addedControl.textContent = 'New control';
          document.querySelector('main').append(addedControl);
          const again = """ + w.PRESENT + """;
          return JSON.stringify([before, first, again,
            style(added), style(addedAnswer), style(addedControl),
            style(document.querySelector('[data-noctalia-answer]'))]);
        })()"""
        self.assertEqual(self.evaluate(page, script), ["0", [True, "1", "visible", "hidden", "hidden", "hidden"],
                                                       True, "hidden", "hidden", "hidden", "visible"])

    def test_answer_mask_shows_guest_and_signed_in_answers(self):
        for html in [
            '<main><div data-message-role="assistant">Guest answer</div></main>',
            '<main><div data-message-author-role="assistant">Signed in answer</div></main>',
        ]:
            script = ("JSON.stringify([" + w.PRESENT +
                      ", getComputedStyle(document.documentElement).opacity, " +
                      "getComputedStyle(document.querySelector('[data-noctalia-answer]')).visibility])")
            self.assertEqual(self.evaluate(html, script),
                [True, "1", "visible"])

    def test_present_is_false_without_installed_mask(self):
        view = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
        view.get_settings().set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
        self.view, old_view = view, self.view
        try:
            self.assertFalse(self.evaluate('<main><div data-message-role="assistant">Answer</div></main>',
                                           "JSON.stringify(" + w.PRESENT + ")"))
        finally:
            self.view = old_view
            view.destroy()

    def test_preload_never_touches_or_submits_a_draft(self):
        for controls in ["<button>Log in</button>", "<button>GPT-6.2 Sol</button><button>Instant</button>"]:
            for draft in ["", "Already here"]:
                html = f"""<form>{controls}<textarea id="prompt-textarea">{draft}</textarea>
                    <button type="button" aria-label="Send" onclick="this.id='sent'">Send</button></form>"""
                script = f"""(() => {{
                    const check = () => {w.SCRIPT}(null);
                    return JSON.stringify([check(), check(), document.querySelector("textarea").value,
                                           !!document.getElementById("sent")]);
                }})()"""
                self.assertEqual(self.evaluate(html, script), ["ready", "ready", draft, False])

    def test_one_click(self):
        for model in ("GPT-6.2 Sol", "GPT‑6.2"):
            data, question = self.exercise(model, "Instant")
            self.assertEqual(data, ["filled", "sol", "sol", question, "1"])

    def test_signed_out(self):
        data, question = self.exercise("Log in", "")
        self.assertEqual(data, ["filled", "guest", "guest", question, "1"])

    def compact(self, selected, effort="Instant", popup=""):
        # The closed control has no model name. The checked radio may be Default.
        html = f"""
        <form onsubmit="return false">
          <button type="button" aria-label="Select ChatGPT model" aria-expanded="false"
            aria-controls="picker" onclick="this.setAttribute('aria-expanded','true');
            document.getElementById('picker').hidden=false">Instant</button>
          <div role="textbox" contenteditable="true"></div>
          <button type="button" aria-label="Send" onclick="this.dataset.sent =
            Number(this.dataset.sent || 0) + 1">Send</button>
        </form>
        <div role="menu" id="picker" hidden onkeydown="if(event.key==='Escape'){{
            this.hidden=true;
            document.querySelector('button').setAttribute('aria-expanded','false');
        }}">
            <div role="menuitem" aria-label="Select model">{selected}<br>{effort}</div>
            <div role="menuitemradio" aria-checked="true">Default</div>
            <div role="menuitemradio" aria-checked="false">GPT-6.2 Sol Instant</div>
        </div>{popup}"""
        script = f"""(() => {{
            const ask = () => {w.SCRIPT}("test");
            const states = [];
            for(let i=0;i<5;i++) {{
                const state = ask();
                states.push(state);
                if (["wrong-model","dialog"].includes(state)) break;
            }}
            return JSON.stringify([states, document.querySelector('[role=textbox]').innerText,
                document.querySelector('[aria-label=Send]').dataset.sent || '0',
                document.getElementById('picker').hidden]);
        }})()"""
        return self.evaluate(html, script)

    def test_compact_signed_in_picker(self):
        for model in ("6.2 Sol", "GPT‑6.2 Sol"):
            self.assertEqual(self.compact(model),
                             [["checking", "checking", "filled", "sol", "sol"], "test", "1", True])

    def test_never_selects_an_unverified_option(self):
        for model, level in [("6.3 Astra", "Instant"), ("6.2 Sol", "High"), ("6.2 Sol Work", "Instant")]:
            self.assertEqual(self.compact(model, level),
                             [["checking", "wrong-model"], "", "0", True])

    def test_modal(self):
        popup = '<div role="dialog" aria-modal="true">Sign in</div>'
        self.assertEqual(self.compact("6.2 Sol", popup=popup), [["dialog"], "", "0", True])

    def test_reply_surfaces(self):
        for html in [
            '<div data-chatgpt-assistant-response><div data-response-body><p>Sample</p></div></div>',
            '<li data-message-role="assistant"><p>Sample</p></li>',
            '<div data-message-author-role="assistant">Sample</div>',
        ]:
            page = '<main><div data-message-role="user">Question</div>' + html + '</main>'
            self.assertTrue(self.evaluate(page, "JSON.stringify(" + w.PRESENT + ")"))
        self.assertFalse(self.evaluate('<main><div data-response-body>Question</div></main>',
                                       "JSON.stringify(" + w.PRESENT + ")"))

    def test_copy_shortcut_uses_only_rendered_reply(self):
        page = """<main><div data-message-role="user">Private question</div>
            <div data-message-role="assistant">First line<br>Second line 🌎
                <span aria-hidden="true">Hidden</span><span data-assistant-message-actions>Actions</span>
            </div></main><textarea>Private draft</textarea>"""
        self.assertTrue(self.evaluate(page, "JSON.stringify(" + w.PRESENT + ")"))
        result = w.Result.__new__(w.Result)
        result.view, result.turn = self.view, 0
        result.visible, result.finished = True, False
        result.copy_button = Gtk.Button(label="Copy")
        result.copy_timeout = None
        event = SimpleNamespace(keyval=w.Gdk.KEY_c, state=w.Gdk.ModifierType.CONTROL_MASK)
        with patch.object(Gtk, "Clipboard") as clipboard:
            self.assertFalse(result.key(None, event))
            event.keyval = w.Gdk.KEY_C
            event.state |= w.Gdk.ModifierType.SHIFT_MASK
            self.assertTrue(result.key(None, event))
            # Wait for the previous evaluation in the same WebKit world.
            self.evaluate(None, "JSON.stringify(true)")
            clipboard.get.assert_called_once_with(w.Gdk.SELECTION_CLIPBOARD)
            clipboard.get.return_value.set_text.assert_called_once_with("First line\nSecond line 🌎", -1)
            self.assertEqual(result.copy_button.get_label(), "Copied")
            GLib.source_remove(result.copy_timeout)
            result.reset_copy()
            self.assertEqual(result.copy_button.get_label(), "Copy")

    def test_copy_ignores_late_results_and_empty_replies(self):
        result = w.Result.__new__(w.Result)
        result.view, result.turn = Mock(), 0
        result.visible, result.finished = True, False
        result.copy_button, result.copy_timeout = Mock(), None
        with patch.object(Gtk, "Clipboard") as clipboard, patch.object(GLib, "timeout_add"):
            for case in ("new turn", "closed", "empty"):
                result.copy_reply()
                callback = result.view.evaluate_javascript.call_args.args[-1]
                result.view.evaluate_javascript_finish.return_value.to_string.return_value = (
                    "   " if case == "empty" else "stale")
                if case == "new turn":
                    result.turn += 1
                result.finished = case == "closed"
                callback(result.view, None)
                result.finished = False
            clipboard.get.assert_not_called()
            result.copy_button.set_label.assert_called_once_with("No text")

    def test_streaming_reply_is_visible_before_completion_and_keeps_position(self):
        page = """<main><button>Hidden composer</button>
            <div data-turn-response data-local-conversation-final-assistant>
                <div data-chatgpt-assistant-response id="assistant">
                    <div data-dil-response><div>Streaming<br></div></div>
                </div>
            </div></main>"""
        page = page.replace("Streaming<br>", "Streaming<br>" * 80)
        script = """(() => {
            const shown = """ + w.PRESENT + """;
            const reply = document.querySelector('[data-noctalia-answer]');
            reply.scrollTop = 320;
            reply.dispatchEvent(new Event("scroll"));
            return JSON.stringify([shown, getComputedStyle(reply).visibility,
              getComputedStyle(document.querySelector('button')).visibility, reply.scrollTop]);
        })()"""
        self.assertEqual(self.evaluate(page, script), [True, "visible", "hidden", 320])
        self.assertIn("Streaming", self.evaluate(None, "JSON.stringify(noctaliaReply.text())"))
        self.assertTrue(self.evaluate(None, """(() => {
            const final = document.createElement('div');
            final.setAttribute('data-response-body', '');
            final.innerHTML = 'Complete<br>'.repeat(90);
            document.querySelector('#assistant').replaceChildren(final);
            return JSON.stringify(true);
        })()"""))
        # No repeated PRESENT call. WebKit must switch to the new node itself.
        self.assertEqual(self.evaluate(None, """(() => {
            const final = document.querySelector('[data-noctalia-answer]');
            return JSON.stringify([final.textContent.startsWith('Complete'),
                getComputedStyle(final).visibility, final.scrollTop,
                getComputedStyle(document.querySelector('button')).visibility]);
        })()"""), [True, "visible", 320, "hidden"])
        self.assertTrue(self.evaluate(None, "JSON.stringify(noctaliaReply.text().startsWith('Complete'))"))

    def test_unrelated_streaming_content_stays_hidden(self):
        for html in [
            '<div data-dil-response>Question</div>',
            '<div data-chatgpt-assistant-response><div data-dil-response>Other</div></div>',
            '<div data-turn-response data-local-conversation-final-assistant>'
            '<div data-chatgpt-assistant-response><div data-dil-response></div></div></div>',
        ]:
            script = ("JSON.stringify([" + w.PRESENT +
                      ", getComputedStyle(document.documentElement).opacity])")
            self.assertEqual(self.evaluate('<main>' + html + '</main>', script), [False, "0"])

    def test_scrolls_the_masked_reply_without_moving_the_page(self):
        rows = "".join(f'<div id="line-{i}" style="height:48px">Line {i}</div>' for i in range(24))
        page = f'''<main><div data-message-role="user" id="question">Question</div>
          <div data-message-role="assistant" id="answer">{rows}</div>
          <button id="control">Hidden composer control</button></main>'''
        self.assertTrue(self.evaluate(page, "JSON.stringify(" + w.PRESENT + ")"))

        result = w.Result.__new__(w.Result)
        result.visible, result.finished = True, False
        directions = (w.Gdk.ScrollDirection.UP, w.Gdk.ScrollDirection.DOWN,
                      w.Gdk.ScrollDirection.SMOOTH)

        def scroll(direction, dx=0, dy=0):
            event = SimpleNamespace(direction=direction,
                                    get_scroll_deltas=lambda: (True, dx, dy))
            return result.scroll(self.view, event)

        def state():
            return self.evaluate(None, """JSON.stringify((() => {
              const answer = document.querySelector('[data-noctalia-answer]');
              const last = answer.querySelector('.noctalia-reply').lastElementChild.getBoundingClientRect();
              return [answer.scrollTop, answer.scrollHeight, answer.clientHeight,
                document.documentElement.scrollTop, document.body.scrollTop,
                getComputedStyle(document.querySelector('#control')).visibility,
                last.bottom <= answer.clientHeight && last.top >= 0];
            })())""")

        initial = state()
        self.assertGreater(initial[1], initial[2])
        self.assertEqual(initial[0], 0)
        self.assertEqual(initial[5], "hidden")

        for _ in range(48):
            scroll(directions[1])
        bottom = state()
        self.assertGreater(bottom[0], 0)
        self.assertTrue(bottom[6], "the final synthetic answer row should be visible")
        self.assertEqual(bottom[3:5], [0, 0], "the outer document must stay fixed")

        for _ in range(48):
            scroll(directions[0])
        top = state()
        self.assertEqual(top[0], 0)
        self.assertEqual(top[3:5], [0, 0])

        self.assertTrue(scroll(directions[2], 0, 120))
        smooth_down = state()[0]
        self.assertGreater(smooth_down, 0)
        before_horizontal = state()[0]
        self.assertFalse(scroll(directions[2], 120, 0))
        self.assertEqual(state()[0], before_horizontal)

    def test_follow_up_reuses_chat_and_waits_for_a_new_answer(self):
        page = """<main></main><form>
            <button>GPT-6.2 Sol</button><button>Instant</button>
            <textarea id="prompt-textarea"></textarea>
            <button type="button" data-testid="send-button" onclick="
                this.dataset.count = Number(this.dataset.count || 0) + 1;
                document.querySelector('textarea').value = ''">Send</button></form>"""
        def ask(text, turn):
            return self.evaluate(None, "JSON.stringify(" + w.SCRIPT +
                                 "(" + json.dumps(text) + f", {turn}))")

        self.assertEqual(self.evaluate(page, "JSON.stringify(" + w.SCRIPT + "(null))"), "ready")
        self.assertEqual(ask("first", 0), "filled")
        self.assertEqual(ask("first", 0), "sol")
        self.assertTrue(self.evaluate(None, """
            history.replaceState(null, '', '/c/test-chat');
            document.querySelector('main').innerHTML =
                '<div data-message-role="assistant"><a href="/source" target="_blank">First</a></div>';
            document.querySelector('form').insertAdjacentHTML('beforeend',
                '<button data-testid="stop-button">Stop</button>');
            JSON.stringify(""" + w.PRESENT + ")"))
        self.assertEqual(ask("next", 1), "busy")
        self.assertEqual(self.evaluate(None, "JSON.stringify(noctaliaReply.text())"), "First")
        self.assertTrue(self.evaluate(None, """
            document.querySelector('[data-testid="stop-button"]').remove();
            JSON.stringify(!!document.querySelector('[data-noctalia-answer]'))"""))
        for turn in (1, 2):
            self.assertEqual(ask("next", turn), "filled")
            self.assertEqual(ask("next", turn), "sol")
            self.assertEqual(ask("next", turn), "sol")
            self.assertFalse(self.evaluate(None, "JSON.stringify(" + w.PRESENT + ")"))
            self.assertEqual(self.evaluate(None, "JSON.stringify(noctaliaReply.text())"), "")
            self.assertEqual(self.evaluate(None, """
                var thread = document.querySelector('[data-noctalia-answer]');
                JSON.stringify([thread.querySelector('a').href,
                    thread.lastElementChild.previousElementSibling.textContent,
                    getComputedStyle(thread).visibility])"""),
                ["https://chatgpt.com/source", "next", "visible"])
            self.assertEqual(self.evaluate(None, """
                document.querySelector('main').insertAdjacentHTML('beforeend',
                    '<div data-message-role="assistant">Next</div>');
                JSON.stringify([""" + w.PRESENT + """,
                    Array.from(document.querySelector('[data-noctalia-answer]').children, e => e.textContent),
                    document.querySelector('[data-testid]').dataset.count])"""),
                [True, ["first", "First"] + ["next", "Next"] * turn, str(turn + 1)])
            self.assertEqual(self.evaluate(None, "JSON.stringify(noctaliaReply.text())"), "Next")
        self.evaluate(None, """document.querySelector('form button').textContent = 'Other';
            JSON.stringify(true)""")
        self.assertEqual(ask("blocked", 3), "choose")
        self.assertEqual(self.evaluate(None, "JSON.stringify(document.querySelector('textarea').value)"), "")

    def test_web_providers_only_send_on_explicit_activation(self):
        for key in ("gemini", "deepseek"):
            site = w.SITES[key]
            editor = ('<div class="ql-editor" role="textbox" contenteditable="true"></div>'
                      if key == "gemini" else '<textarea id="chat-input"></textarea>')
            html = editor + '<button aria-label="Send message" onclick="this.textContent += 1"></button>'
            script = site.bootstrap + """; JSON.stringify([
                webAssistant.compose(null), document.querySelector('button').textContent,
                webAssistant.compose('hello 🌎'), webAssistant.compose('hello 🌎'),
                webAssistant.compose('hello 🌎'), document.querySelector('button').textContent])"""
            with self.subTest(site=key):
                self.assertEqual(self.evaluate(html, script, site.url),
                                 ["ready", "", "filled", "web", "web", "1"])
                self.assertEqual(self.evaluate(html, script, w.URL),
                                 ["setup", "", "setup", "setup", "setup", ""])
                self.assertEqual(self.evaluate(html, script, urljoin(site.url, "/sign_in")),
                                 ["setup", "", "setup", "setup", "setup", ""])

    def test_deepseek_unlabeled_send_uses_enter_once(self):
        site = w.SITES["deepseek"]
        html = """<textarea id="chat-input" onkeydown="if (event.key === 'Enter') this.rows++"></textarea>
                  <button onclick="this.textContent = 'wrong'"></button>"""
        script = site.bootstrap + """; const ask = () => webAssistant.compose("hello");
            JSON.stringify([ask(), ask(), ask(), document.querySelector("textarea").rows,
                document.querySelector("button").textContent])"""
        self.assertEqual(self.evaluate(html, script, site.url), ["filled", "web", "web", 3, ""])

    def test_gemini_follow_up_stays_in_the_original_chat(self):
        site = w.SITES["gemini"]
        html = """<div class="ql-editor" role="textbox" contenteditable="true"></div>
                  <button aria-label="Send message" onclick="document.querySelector('div').innerText=''; this.textContent += 1"></button>"""
        script = site.bootstrap + """; const ask = () => webAssistant.compose("next", 1);
            webAssistant.compose("first"); webAssistant.compose("first");
            history.replaceState(null, "", "/app/first");
            document.body.insertAdjacentHTML("beforeend",
                "<model-response><message-content>Answer</message-content></model-response>");
            const first = """ + w.PRESENT + """;
            const stop = document.createElement("button");
            stop.setAttribute("aria-label", "Stop response");
            document.body.append(stop);
            const busy = ask();
            stop.remove();
            const retry = ask();
            history.replaceState(null, "", "/app/unrelated");
            JSON.stringify([first, busy, retry, ask(), document.querySelector("button").textContent])"""
        self.assertEqual(self.evaluate(html, script, site.url), [True, "busy", "filled", "other", "1"])

    def test_web_providers_preserve_drafts_and_do_not_send_into_old_chats(self):
        for key, html, old in [
            ("gemini", '<div class="ql-editor" role="textbox" contenteditable="true">draft</div>',
             "https://gemini.google.com/app/old"),
            ("deepseek", '<textarea id="chat-input">draft</textarea>', "https://chat.deepseek.com/a/chat/s/old"),
        ]:
            site = w.SITES[key]
            script = site.bootstrap + """; JSON.stringify(webAssistant.compose("other"))"""
            with self.subTest(site=key):
                self.assertEqual(self.evaluate(html, script, site.url), "draft")
                self.assertEqual(self.evaluate(html, script, old), "other")
                self.assertEqual(self.evaluate(html + '<dialog open>Consent</dialog>', script, site.url), "dialog")

    def test_web_providers_render_only_their_current_answer(self):
        for key, editor, reply in [
            ("gemini", '<div class="ql-editor" role="textbox" contenteditable="true"></div>',
             '<model-response><message-content><div class="markdown">Answer</div></message-content></model-response>'),
            ("deepseek", '<textarea id="chat-input"></textarea>',
             '<div class="ds-message"><div class="ds-think-content"><div class="ds-markdown">Hidden</div></div>'
             '<div class="ds-markdown">Answer</div></div>'),
        ]:
            site = w.SITES[key]
            html = editor + '<button aria-label="Send" onclick="document.querySelector(\'textarea\').value=\'\'"></button>'
            if key == "gemini":
                html = editor + '<button aria-label="Send message" onclick="document.querySelector(\'div\').innerText=\'\'"></button>'
            code = site.bootstrap + """; const present = () => """ + w.PRESENT + """;
                const ask = (s, n) => webAssistant.compose(s, n);
                const add = text => document.body.insertAdjacentHTML("beforeend", text);
                const answer = """ + json.dumps(reply) + """;
                ask("one", 0); ask("one", 0);
                add(answer);
                const first = present();
                const next = [ask("two", 1), ask("two", 1), present()];
                add(answer.replace("Answer", "Second"));
                JSON.stringify([first, next, present(),
                    [...document.querySelector("[data-noctalia-answer]").children].map(e => e.textContent)])"""
            with self.subTest(site=key):
                self.assertEqual(self.evaluate(html, code, site.url),
                                 [True, ["filled", "web", False], True, ["one", "Answer", "two", "Second"]])

    def test_deny_ambiguous(self):
        for model, level in [("GPT-6.2 Astra", "Instant"), ("GPT-6.2 Sol Work", "Instant"),
                             ("GPT-6.2 Sol", "High"), ("Default", "Instant"), ("Log in", "GPT-6.2 Sol Instant"), ("", ""),
                             ("GPT-6.2 Sol", "Instant / Medium")]:
            data, _ = self.exercise(model, level)
            self.assertEqual(data, ["choose"] * 3 + ["", "0"], (model, level))

    def test_site_and_draft(self):
        for url in ["https://example.org/", "https://chatgpt.com/c/example"]:
            data, _ = self.exercise("GPT-6.2 Sol", "Instant", url=url)
            self.assertEqual(data, ["other"] * 3 + ["", "0"])
        data, _ = self.exercise("GPT-6.2 Sol", "Instant", draft="Existing")
        self.assertEqual(data, ["draft"] * 3 + ["Existing", "0"])


if __name__ == "__main__":
    unittest.main()
