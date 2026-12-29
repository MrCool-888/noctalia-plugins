# ChatGPT for Noctalia

Press Super+Space, choose **Providers → ChatGPT**, or type `/gpt` followed by a question. As soon as the provider opens, it loads ChatGPT in the background. The row changes from **Loading…** to **Ready**. Press Enter to send, even while it is loading. The reply starts appearing below the ChatGPT row while ChatGPT is still writing. Move the pointer over the answer and use the mouse wheel or a two-finger touchpad scroll to read more. Your scroll position carries over when the reply finishes. Enter goes back and Escape closes the launcher.

- Signed out, ChatGPT chooses its available free model. Guest limits still apply.
- To use an account, open **Sign in or change model** in this provider. This is the only action that shows the full site. Select GPT-6.2 Sol with Instant, then close setup. If the button only shows Instant, the plugin checks the active model inside the picker without changing the selection. The session is separate from your normal browser. If the controls do not confirm the selection, the provider stops before submitting the question.
- ChatGPT controls model availability and usage. Turn off automatic changes to higher reasoning in ChatGPT if available. See [model selection](https://help.openai.com/en/articles/20001354-choosing-a-model-in-chatgpt) and [shared usage](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits).

## How it works

Noctalia 5.8 loads the Luau provider. Typing `/gpt` or choosing ChatGPT in Providers starts a single hidden WebKit session. The session checks the model without filling the composer. Only Enter on Ask or a click on that row passes your question to the page. Closing the launcher ends the session. An unused preload expires 90 seconds after it becomes ready, including if you switch tabs without closing the launcher. The next edit or submission starts a fresh session if needed. No Codex process, API key, or separate inference service is involved. Each question starts a new chat and follows the site's account and history settings. Closing the launcher stops the local view and cannot retract an already submitted question.

The launcher API offers text rows and icons. The plugin aligns a keyboard-transparent Wayland layer with the results area so WebKit can render the live assistant turn itself. The result view starts hidden before navigation. The provider checks that the page controls are hidden and the reply is visible before showing the layer. Lua receives status messages only. The plugin does not read the reply text into Lua, maintain a transcript, or read the clipboard. The question crosses a private runtime file under `$XDG_RUNTIME_DIR/noctalia-chatgpt`. WebKit stores its session in `~/.local/share/noctalia-chatgpt` and cache in `~/.cache/noctalia-chatgpt`.

This integration targets Hyprland, Noctalia's Full launcher with bottom search, and the English ChatGPT controls. A different launcher layout, website redesign, account challenge, or free usage limit can affect it. Use Enter to dismiss an answer before changing tabs.

## Installation and checks

See the [installation instructions](../README.md). The plugin requires Python 3, PyGObject, GTK 3, WebKitGTK 4.1, gtk-layer-shell and Hyprland.

From this folder, run the following checks in a graphical session. They use local test pages and send no questions.

```sh
noctalia plugins lint .
lua tests/provider.lua
python3 -B tests/test_webchat.py
```

Disable with `noctalia msg plugins disable landon/chatgpt`. To enable again, run `noctalia msg plugins enable landon/chatgpt`.
