# ChatGPT for Noctalia

Press Super+Space, choose **Providers → ChatGPT**, or type `/gpt` followed by a question. As soon as the provider opens, it loads ChatGPT in the background. The row changes from **Loading…** to **Ready**. Press Enter to send, even while it is loading. When the reply starts, a chat panel opens in place of the launcher. Move the pointer over the answer and use the mouse wheel or a two-finger touchpad scroll to read more. Your scroll position carries over when the reply finishes. Type a follow-up and press Enter or click Send to continue the same conversation. Scroll up to read earlier questions and answers in this chat. Click a web link in any reply to open it in your default browser. Escape, the close button, or a click outside the panel dismisses it.

Click **Copy** or press **Ctrl+Shift+C** to copy the latest assistant reply as plain text. If the reply is still streaming, you get the text shown so far. Earlier turns, your question and any follow-up draft stay out of the copy. **Ctrl+C** still copies selected text. Your system clipboard manager may keep a history of copied replies.

- Signed out, ChatGPT chooses its available free model. Guest limits still apply.
- To use an account, open **Sign in or change model** in this provider. This is the only action that shows the full site. Select GPT-6.2 Sol with Instant, then close setup. If the button only shows Instant, the plugin checks the active model inside the picker without changing the selection. The session is separate from your normal browser. If the controls do not confirm the selection, the provider stops before submitting the question.
- ChatGPT controls model availability and usage. Turn off automatic changes to higher reasoning in ChatGPT if available. See [model selection](https://help.openai.com/en/articles/20001354-choosing-a-model-in-chatgpt) and [shared usage](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits).

## How it works

Noctalia 5.8 loads the Luau provider. Typing `/gpt` or choosing ChatGPT in Providers starts a single hidden WebKit session. The session checks the model without filling the composer. Enter or a click on Ask sends the initial question. Follow-ups stay in the local field until you press Enter or click Send. Closing the launcher before the first reply cancels the local session. After the handoff, closing the chat panel ends it. An unused preload expires 90 seconds after it becomes ready, including if you switch tabs without closing the launcher. The next edit or submission starts a fresh session if needed. No Codex process, API key, or separate inference service is involved. Each new launcher session starts a fresh chat and follows the site’s account and history settings. Closing the view cannot retract an already submitted question.

The launcher API offers text rows and icons. The launcher grabs pointer input, so the plugin closes it and opens a GTK Wayland layer on the same display for WebKit and the follow-up field. The result view starts hidden before navigation. The provider checks that the page controls are hidden and the reply is visible before showing the layer. Lua receives status messages only. The panel keeps the current conversation in memory until you close it. The plugin does not save a separate transcript or read the clipboard. Only the initial question crosses a private runtime file under `$XDG_RUNTIME_DIR/noctalia-chatgpt`. WebKit stores its session in `~/.local/share/noctalia-chatgpt` and cache in `~/.cache/noctalia-chatgpt`.

This integration targets Hyprland, Noctalia's Full launcher with bottom search, and the English ChatGPT controls. A different launcher layout, website redesign, account challenge, or free usage limit can affect it.

## Installation and checks

See the [installation instructions](../README.md). The plugin requires Python 3, PyGObject, GTK 3, WebKitGTK 4.1, gtk-layer-shell and Hyprland.

From this folder, run the following checks in a graphical session. They use local test pages and send no questions.

```sh
noctalia plugins lint .
lua tests/provider.lua
python3 -B -m unittest discover -s tests
```

To disable or re-enable the plugin, search for **ChatGPT** in the Noctalia plugin store and use its toggle.
