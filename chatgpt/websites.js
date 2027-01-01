// Runs in a private WebKit world. Never reuse a composer across providers.
(site => {
    const gemini = site === "gemini";
    const origin = gemini ? "https://gemini.google.com" : "https://chat.deepseek.com";
    const home = gemini ? /^\/(?:u\/\d+\/)?app\/?$/ : /^\/$/;
    const chat = gemini ? /^\/(?:u\/\d+\/)?app\/[\w-]+\/?$/ : /^\/a\/chat\/s\/[\w-]+\/?$/;
    const onChatPage = () => location.origin === origin &&
        (home.test(location.pathname) || chat.test(location.pathname));
    const visible = el => el.getClientRects().length && getComputedStyle(el).visibility !== "hidden";
    const anyVisible = selector => [...document.querySelectorAll(selector)].find(visible);
    function answers() {
        if (!onChatPage() || (conversation !== null && location.pathname !== conversation)) return [];
        if (gemini) {
            return [...document.querySelectorAll("model-response")].map(node =>
                node.querySelector("message-content .markdown") || node.querySelector("message-content")
            ).filter(Boolean);
        }
        // DeepSeek can render a separate thinking block before the final markdown.
        return [...document.querySelectorAll(".ds-message")].map(message =>
            [...message.querySelectorAll(".ds-markdown")].filter(node =>
                !node.closest(".ds-think-content, [data-thinking], [aria-hidden=true]")).pop()
        ).filter(Boolean);
    }

    const busy = () => !!document.querySelector(
        'button[aria-label="Stop response"], button[aria-label="Stop generating"], ' +
        '[role=button][aria-label="Stop"], button.stop-button, .ds-typing-indicator'
    );
    let sent = false;
    let turn = 0;
    let conversation = null;
    function compose(question, next = 0) {
        if (!onChatPage()) return "setup";
        if (conversation !== null && location.pathname !== conversation) return "other";
        if (next !== turn) {
            if (!sent || next !== turn + 1 || !globalThis.noctaliaReply) return "other";
            if (busy()) return "busy";
            globalThis.noctaliaReply.next();
            turn = next;
            sent = false;
        }
        if (sent) return "web";
        if (!turn && (!home.test(location.pathname) || answers().length)) return "other";
        if (anyVisible('[role=dialog][aria-modal=true], dialog[open]')) return "dialog";
        const editor = anyVisible(gemini
            ? '.ql-editor[contenteditable=true][role=textbox]'
            : 'textarea#chat-input, textarea[placeholder*="DeepSeek"]');
        if (!editor) return "loading";
        if (question === null) return "ready";
        const draft = () => (editor.isContentEditable ? editor.innerText : editor.value).trim();
        if (draft() && draft() !== question) return "draft";
        if (!draft()) {
            editor.focus();
            if (editor.isContentEditable) {
                document.execCommand("insertText", false, question);
            } else {
                Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(editor, question);
                editor.dispatchEvent(new Event("input", {bubbles: true}));
            }
            return "filled";
        }
        const button = anyVisible(gemini
            ? 'button[aria-label="Send message"], button.send-button'
            : 'button[aria-label="Send"], button[aria-label="Send message"], [role=button][aria-label="Send message"], [role=button][aria-label="Send"]');
        if (button?.disabled || button?.getAttribute("aria-disabled") === "true" ||
            (!button && gemini) || busy() || draft() !== question) return "filled";
        sent = true;
        globalThis.launcherQuestion = question;
        if (button) button.click();
        else {
            // Some DeepSeek layouts expose only an unlabeled icon. Use the focused
            // chat input's Enter action instead of guessing which icon submits.
            editor.dispatchEvent(new KeyboardEvent("keydown", {
                key: "Enter", code: "Enter", keyCode: 13, bubbles: true, cancelable: true
            }));
        }
        if (turn) globalThis.noctaliaReply.sent();
        return "web";
    }
    function rememberChat() {
        if (conversation === null && chat.test(location.pathname)) conversation = location.pathname;
    }
    return {onChatPage, compose, answers, busy, rememberChat};
})
